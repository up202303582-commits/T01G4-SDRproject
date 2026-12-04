#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Master - recetor 802.11a/g/p (fonte: ficheiro / Pluto)
# GNU Radio version: 3.10.12.0

from PyQt5 import Qt
from gnuradio import qtgui
from PyQt5 import QtCore
from PyQt5.QtCore import QObject, pyqtSlot
from gnuradio import blocks
from gnuradio import fft
from gnuradio.fft import window
from gnuradio import filter
from gnuradio.filter import firdes
from gnuradio import gr
import sys
import signal
from PyQt5 import Qt
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation
from gnuradio import iio
import ieee802_11
import master_pcap_stats as pcap_stats  # embedded python block
import sip
import threading


def snipfcn_entrada(self):
    import os as _os, sys as _sys

    # O file source abre o caminho no construtor e o pcap e escrito num caminho relativo:
    # passar para a pasta do master.py faz os dois apontarem sempre ao mesmo sitio, seja
    # qual for a pasta de onde se arranca (GRC, run.ps1, python Master/master.py).
    try:
        _aqui = _os.path.dirname(_os.path.abspath(_sys.argv[0]))
        if _os.path.isdir(_aqui) and _os.path.abspath(_os.getcwd()) != _aqui:
            _os.chdir(_aqui)
    except Exception:
        pass
    _ent = getattr(self, "input_file", "")
    _abs = _ent if _os.path.isabs(_ent) else _os.path.abspath(_ent)
    if _os.path.exists(_abs):
        print("entrada (ficheiro):", _abs, flush=True)
    else:
        print("entrada (ficheiro):", _abs, "(NAO EXISTE - este grupo nao arranca; corre Master/setup.sh)", flush=True)

def snipfcn_fecho_seguro(self):
    import atexit, os, sys, threading

    # A janela fecha de imediato; o fluxo para num fio e o processo sai quando o
    # stop acabar. Nada aqui bloqueia a thread do Qt (era o que deixava a janela
    # sem responder e o Run do GRC preso a espera do watchdog).
    _stop_real, _wait_real = self.stop, self.wait
    _pedido = threading.Event()   # stop pedido (uma so vez)
    _parado = threading.Event()   # _stop_real + _wait_real terminaram

    def _pedir_stop(*_a):
        if _pedido.is_set():
            return
        _pedido.set()
        try:
            self.hide()
        except Exception:
            pass

        def _trabalho():
            try:
                _stop_real()
                _wait_real()
            except Exception:
                pass
            for _s in (sys.stdout, sys.stderr):
                try:
                    _s.flush()
                except Exception:
                    pass
            _parado.set()
            # sai já, sem o teardown do Qt/Python (era aí que o fecho se prendia)
            os._exit(0)

        threading.Thread(target=_trabalho, name="fecho", daemon=True).start()
        # sai imediatamente: nao espera pelo stop() nem pelo teardown do Qt
        for _s in (sys.stdout, sys.stderr):
            try:
                _s.flush()
            except Exception:
                pass
        os._exit(0)
        # rede: se um bloco se recusar a parar, o processo sai em 5 s
        def _limite():
            if not _parado.is_set():
                os._exit(0)
        _t = threading.Timer(5.0, _limite)
        _t.daemon = True
        _t.start()

    def _esperar_stop(*_a):
        # so a saida do processo espera pelo stop; a janela nao
        _parado.wait(6.0)

    class _FiltroFecho(Qt.QObject):
        # o main() gerado pelo GRC acaba em qapp.exec_() sem stop/wait: fechar a
        # janela tem de parar o fluxo, senao fica vivo com o socket e o pcap abertos
        def eventFilter(self, obj, ev):
            if ev.type() == Qt.QEvent.Close:
                _pedir_stop()
            return False

    self.stop = _pedir_stop
    self.wait = lambda *a: None
    self._filtro_fecho = _FiltroFecho()
    self.installEventFilter(self._filtro_fecho)
    _app = Qt.QApplication.instance()
    if _app is not None:
        _app.aboutToQuit.connect(_pedir_stop)
    atexit.register(_esperar_stop)
    _fonte = "Pluto" if hasattr(self, "pluto") else (
        "ficheiro" if hasattr(self, "rx_src") else "simulado (TX interno)")
    print("fonte:", _fonte, flush=True)
    print("pcap:", os.path.abspath("cdig_80211a.pcap"), flush=True)


def snippets_main_after_init(tb):
    snipfcn_fecho_seguro(tb)

def snippets_init_before_blocks(tb):
    snipfcn_entrada(tb)

class master(gr.top_block, Qt.QWidget):

    def __init__(self):
        gr.top_block.__init__(self, "Master - recetor 802.11a/g/p (fonte: ficheiro / Pluto)", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("Master - recetor 802.11a/g/p (fonte: ficheiro / Pluto)")
        qtgui.util.check_set_qss()
        try:
            self.setWindowIcon(Qt.QIcon.fromTheme('gnuradio-grc'))
        except BaseException as exc:
            print(f"Qt GUI: Could not set Icon: {str(exc)}", file=sys.stderr)
        self.top_scroll_layout = Qt.QVBoxLayout()
        self.setLayout(self.top_scroll_layout)
        self.top_scroll = Qt.QScrollArea()
        self.top_scroll.setFrameStyle(Qt.QFrame.NoFrame)
        self.top_scroll_layout.addWidget(self.top_scroll)
        self.top_scroll.setWidgetResizable(True)
        self.top_widget = Qt.QWidget()
        self.top_scroll.setWidget(self.top_widget)
        self.top_layout = Qt.QVBoxLayout(self.top_widget)
        self.top_grid_layout = Qt.QGridLayout()
        self.top_layout.addLayout(self.top_grid_layout)

        self.settings = Qt.QSettings("gnuradio/flowgraphs", "master")

        try:
            geometry = self.settings.value("geometry")
            if geometry:
                self.restoreGeometry(geometry)
        except BaseException as exc:
            print(f"Qt GUI: Could not restore geometry: {str(exc)}", file=sys.stderr)
        self.flowgraph_started = threading.Event()

        ##################################################
        # Variables
        ##################################################
        self.threshold = threshold = 0.56
        self.sync_length = sync_length = 320
        self.samp_rate = samp_rate = 20000000
        self.pluto_uri = pluto_uri = 'ip:192.168.2.1'
        self.pluto_gain = pluto_gain = 40
        self.nwin = nwin = 48
        self.min_plateau = min_plateau = 2
        self.input_file = input_file = "recordings/clip_ch6_20msps.bin"
        self.gain = gain = 1
        self.freq = freq = 2.437e9
        self.escala_rx = escala_rx = 2
        self.eq_algo = eq_algo = 0
        self.delay = delay = 320
        self.bw = bw = 20e6

        ##################################################
        # Blocks
        ##################################################
        snippets_init_before_blocks(self)
        self._threshold_range = qtgui.Range(0.2, 0.9, 0.01, 0.56, 150)
        self._threshold_win = qtgui.RangeWidget(self._threshold_range, self.set_threshold, "Threshold", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._threshold_win, 0, 2, 1, 2)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(2, 4):
            self.top_grid_layout.setColumnStretch(c, 1)
        self._nwin_range = qtgui.Range(16, 96, 8, 48, 150)
        self._nwin_win = qtgui.RangeWidget(self._nwin_range, self.set_nwin, "Janela N_win", "counter_slider", int, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._nwin_win, 0, 0, 1, 2)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
        self._escala_rx_range = qtgui.Range(0.05, 5, 0.05, 2, 200)
        self._escala_rx_win = qtgui.RangeWidget(self._escala_rx_range, self.set_escala_rx, "Escala Y do grafico RX", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._escala_rx_win, 3, 0, 1, 3)
        for r in range(3, 4):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 3):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.throttle = blocks.throttle( gr.sizeof_gr_complex*1, samp_rate, True, 0 if "auto" == "auto" else max( int(float(0.1) * samp_rate) if "auto" == "time" else int(0.1), 1) )
        self.sync_short = ieee802_11.sync_short(0.5, int(min_plateau), False, False)
        self.sync_long = ieee802_11.sync_long(int(sync_length), False, False)
        self.spectrum = qtgui.freq_sink_c(
            2048, #size
            window.WIN_BLACKMAN_hARRIS, #wintype
            0, #fc
            samp_rate, #bw
            "Espetro RX", #name
            1,
            None # parent
        )
        self.spectrum.set_update_time(0.3)
        self.spectrum.set_y_axis((-120), 10)
        self.spectrum.set_y_label('Relative Gain', 'dB')
        self.spectrum.set_trigger_mode(qtgui.TRIG_MODE_FREE, 0.0, 0, "")
        self.spectrum.enable_autoscale(False)
        self.spectrum.enable_grid(True)
        self.spectrum.set_fft_average(0.1)
        self.spectrum.enable_axis_labels(True)
        self.spectrum.enable_control_panel(False)
        self.spectrum.set_fft_window_normalized(False)

        self.spectrum.disable_legend()


        labels = ['', '', '', '', '',
            '', '', '', '', '']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ["blue", "red", "green", "black", "cyan",
            "magenta", "yellow", "dark red", "dark green", "dark blue"]
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]

        for i in range(1):
            if len(labels[i]) == 0:
                self.spectrum.set_line_label(i, "Data {0}".format(i))
            else:
                self.spectrum.set_line_label(i, labels[i])
            self.spectrum.set_line_width(i, widths[i])
            self.spectrum.set_line_color(i, colors[i])
            self.spectrum.set_line_alpha(i, alphas[i])

        self._spectrum_win = sip.wrapinstance(self.spectrum.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._spectrum_win, 6, 3, 3, 3)
        for r in range(6, 9):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(3, 6):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.sl_delay = blocks.delay(gr.sizeof_gr_complex*1, int(delay))
        self.sink_rx = qtgui.time_sink_f(
            8192, #size
            samp_rate, #samp_rate
            "RX - |sinal recebido| (tempo)", #name
            1, #number of inputs
            None # parent
        )
        self.sink_rx.set_update_time(0.3)
        self.sink_rx.set_y_axis(0, escala_rx)

        self.sink_rx.set_y_label('|rx|', "")

        self.sink_rx.enable_tags(True)
        self.sink_rx.set_trigger_mode(qtgui.TRIG_MODE_AUTO, qtgui.TRIG_SLOPE_POS, 0.1, 0, 0, "")
        self.sink_rx.enable_autoscale(False)
        self.sink_rx.enable_grid(True)
        self.sink_rx.enable_axis_labels(True)
        self.sink_rx.enable_control_panel(False)
        self.sink_rx.enable_stem_plot(False)

        self.sink_rx.disable_legend()

        labels = ['RX', 'Signal 2', 'Signal 3', 'Signal 4', 'Signal 5',
            'Signal 6', 'Signal 7', 'Signal 8', 'Signal 9', 'Signal 10']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ['blue', 'red', 'green', 'black', 'cyan',
            'magenta', 'yellow', 'dark red', 'dark green', 'dark blue']
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]
        styles = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        markers = [-1, -1, -1, -1, -1,
            -1, -1, -1, -1, -1]


        for i in range(1):
            if len(labels[i]) == 0:
                self.sink_rx.set_line_label(i, "Data {0}".format(i))
            else:
                self.sink_rx.set_line_label(i, labels[i])
            self.sink_rx.set_line_width(i, widths[i])
            self.sink_rx.set_line_color(i, colors[i])
            self.sink_rx.set_line_style(i, styles[i])
            self.sink_rx.set_line_marker(i, markers[i])
            self.sink_rx.set_line_alpha(i, alphas[i])

        self._sink_rx_win = sip.wrapinstance(self.sink_rx.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._sink_rx_win, 4, 0, 2, 3)
        for r in range(4, 6):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 3):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.sink_c = qtgui.time_sink_f(
            1024, #size
            samp_rate, #samp_rate
            "c[n] - correlacao normalizada", #name
            1, #number of inputs
            None # parent
        )
        self.sink_c.set_update_time(0.3)
        self.sink_c.set_y_axis(0, 1.1)

        self.sink_c.set_y_label('|a|/p', "")

        self.sink_c.enable_tags(True)
        self.sink_c.set_trigger_mode(qtgui.TRIG_MODE_AUTO, qtgui.TRIG_SLOPE_POS, threshold, 0, 0, "")
        self.sink_c.enable_autoscale(False)
        self.sink_c.enable_grid(True)
        self.sink_c.enable_axis_labels(True)
        self.sink_c.enable_control_panel(False)
        self.sink_c.enable_stem_plot(False)

        self.sink_c.disable_legend()

        labels = ['c[n]', 'Signal 2', 'Signal 3', 'Signal 4', 'Signal 5',
            'Signal 6', 'Signal 7', 'Signal 8', 'Signal 9', 'Signal 10']
        widths = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ['blue', 'red', 'green', 'black', 'cyan',
            'magenta', 'yellow', 'dark red', 'dark green', 'dark blue']
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]
        styles = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        markers = [-1, -1, -1, -1, -1,
            -1, -1, -1, -1, -1]


        for i in range(1):
            if len(labels[i]) == 0:
                self.sink_c.set_line_label(i, "Data {0}".format(i))
            else:
                self.sink_c.set_line_label(i, labels[i])
            self.sink_c.set_line_width(i, widths[i])
            self.sink_c.set_line_color(i, colors[i])
            self.sink_c.set_line_style(i, styles[i])
            self.sink_c.set_line_marker(i, markers[i])
            self.sink_c.set_line_alpha(i, alphas[i])

        self._sink_c_win = sip.wrapinstance(self.sink_c.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._sink_c_win, 4, 3, 2, 3)
        for r in range(4, 6):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(3, 6):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.s2v = blocks.stream_to_vector(gr.sizeof_gr_complex*1, 64)
        self._pluto_gain_range = qtgui.Range(0, 70, 1, 40, 20)
        self._pluto_gain_win = qtgui.RangeWidget(self._pluto_gain_range, self.set_pluto_gain, "Ganho Pluto (dB)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._pluto_gain_win, 0, 5, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(5, 6):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.pluto = iio.fmcomms2_source_fc32(pluto_uri if pluto_uri else iio.get_pluto_uri(), [True, True], 0x8000)
        self.pluto.set_len_tag_key('packet_len')
        self.pluto.set_frequency(int(freq))
        self.pluto.set_samplerate(int(samp_rate))
        self.pluto.set_gain_mode(0, 'slow_attack')
        self.pluto.set_gain(0, pluto_gain)
        self.pluto.set_quadrature(True)
        self.pluto.set_rfdc(True)
        self.pluto.set_bbdc(True)
        self.pluto.set_filter_params('Auto', '', 0, 0)
        self.pcap_stats = pcap_stats.blk()
        self.p_eps = blocks.add_const_ff((1e-9))
        self.mult = blocks.multiply_vcc(1)
        self.mag_rx = blocks.complex_to_mag(1)
        self.mag_c = blocks.complex_to_mag(1)
        self.mag2 = blocks.complex_to_mag_squared(1)
        self._gain_range = qtgui.Range(0.1, 100, 0.1, 1, 20)
        self._gain_win = qtgui.RangeWidget(self._gain_range, self.set_gain, "Ganho (sim: TX / ficheiro: RX)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._gain_win, 0, 4, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(4, 5):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.fir_p = filter.fir_filter_fff(1, [1.0]*(int(nwin)+16))
        self.fir_p.declare_sample_delay(0)
        self.fir_c = filter.fir_filter_ccf(1, [1.0]*int(nwin))
        self.fir_c.declare_sample_delay(0)
        self.fft_rx = fft.fft_vcc(64, True, window.rectangular(64), True, 1)
        # Create the options list
        self._eq_algo_options = [0, 1, 2, 3]
        # Create the labels list
        self._eq_algo_labels = ['LS', 'LMS', 'COMB', 'STA']
        # Create the combo box
        self._eq_algo_tool_bar = Qt.QToolBar(self)
        self._eq_algo_tool_bar.addWidget(Qt.QLabel("Equalizador" + ": "))
        self._eq_algo_combo_box = Qt.QComboBox()
        self._eq_algo_tool_bar.addWidget(self._eq_algo_combo_box)
        for _label in self._eq_algo_labels: self._eq_algo_combo_box.addItem(_label)
        self._eq_algo_callback = lambda i: Qt.QMetaObject.invokeMethod(self._eq_algo_combo_box, "setCurrentIndex", Qt.Q_ARG("int", self._eq_algo_options.index(i)))
        self._eq_algo_callback(self.eq_algo)
        self._eq_algo_combo_box.currentIndexChanged.connect(
            lambda i: self.set_eq_algo(self._eq_algo_options[i]))
        # Create the radio buttons
        self.top_grid_layout.addWidget(self._eq_algo_tool_bar, 2, 0, 1, 2)
        for r in range(2, 3):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.eq = ieee802_11.frame_equalizer(ieee802_11.Equalizer(eq_algo), freq, bw, False, False)
        self.div = blocks.divide_ff(1)
        self.decode = ieee802_11.decode_mac(False, False)
        self.d16 = blocks.delay(gr.sizeof_gr_complex*1, 16)
        self.const_post = qtgui.const_sink_c(
            512, #size
            "Constelacao pos-equalizer (48 dados)", #name
            0, #number of inputs
            None # parent
        )
        self.const_post.set_update_time(0.3)
        self.const_post.set_y_axis((-3), 3)
        self.const_post.set_x_axis((-3), 3)
        self.const_post.set_trigger_mode(qtgui.TRIG_MODE_FREE, qtgui.TRIG_SLOPE_POS, 0.0, 0, "")
        self.const_post.enable_autoscale(False)
        self.const_post.enable_grid(False)
        self.const_post.enable_axis_labels(True)

        self.const_post.disable_legend()

        labels = ["", "", "", "", "",
            "", "", "", "", ""]
        widths = [2, 1, 1, 1, 1,
            1, 1, 1, 1, 1]
        colors = ["blue", "red", "green", "black", "cyan",
            "magenta", "yellow", "dark red", "dark green", "dark blue"]
        styles = [0, 3, 3, 3, 3,
            3, 3, 3, 3, 3]
        markers = [0, -1, -1, -1, -1,
            -1, -1, -1, -1, -1]
        alphas = [1.0, 1.0, 1.0, 1.0, 1.0,
            1.0, 1.0, 1.0, 1.0, 1.0]

        for i in range(1):
            if len(labels[i]) == 0:
                self.const_post.set_line_label(i, "Data {0}".format(i))
            else:
                self.const_post.set_line_label(i, labels[i])
            self.const_post.set_line_width(i, widths[i])
            self.const_post.set_line_color(i, colors[i])
            self.const_post.set_line_style(i, styles[i])
            self.const_post.set_line_marker(i, markers[i])
            self.const_post.set_line_alpha(i, alphas[i])

        self._const_post_win = sip.wrapinstance(self.const_post.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._const_post_win, 6, 0, 3, 3)
        for r in range(6, 9):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 3):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.conj = blocks.conjugate_cc()
        self.c_escala = blocks.multiply_const_ff((0.5/threshold))


        ##################################################
        # Connections
        ##################################################
        self.msg_connect((self.decode, 'out'), (self.pcap_stats, 'in'))
        self.msg_connect((self.eq, 'symbols'), (self.const_post, 'in'))
        self.connect((self.c_escala, 0), (self.sync_short, 2))
        self.connect((self.conj, 0), (self.mult, 1))
        self.connect((self.d16, 0), (self.conj, 0))
        self.connect((self.div, 0), (self.c_escala, 0))
        self.connect((self.div, 0), (self.sink_c, 0))
        self.connect((self.eq, 0), (self.decode, 0))
        self.connect((self.fft_rx, 0), (self.eq, 0))
        self.connect((self.fir_c, 0), (self.mag_c, 0))
        self.connect((self.fir_c, 0), (self.sync_short, 1))
        self.connect((self.fir_p, 0), (self.p_eps, 0))
        self.connect((self.mag2, 0), (self.fir_p, 0))
        self.connect((self.mag_c, 0), (self.div, 0))
        self.connect((self.mag_rx, 0), (self.sink_rx, 0))
        self.connect((self.mult, 0), (self.fir_c, 0))
        self.connect((self.p_eps, 0), (self.div, 1))
        self.connect((self.pluto, 0), (self.throttle, 0))
        self.connect((self.s2v, 0), (self.fft_rx, 0))
        self.connect((self.sl_delay, 0), (self.sync_long, 1))
        self.connect((self.sync_long, 0), (self.s2v, 0))
        self.connect((self.sync_short, 0), (self.sl_delay, 0))
        self.connect((self.sync_short, 0), (self.sync_long, 0))
        self.connect((self.throttle, 0), (self.d16, 0))
        self.connect((self.throttle, 0), (self.mag2, 0))
        self.connect((self.throttle, 0), (self.mag_rx, 0))
        self.connect((self.throttle, 0), (self.mult, 0))
        self.connect((self.throttle, 0), (self.spectrum, 0))
        self.connect((self.throttle, 0), (self.sync_short, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("gnuradio/flowgraphs", "master")
        self.settings.setValue("geometry", self.saveGeometry())
        self.stop()
        self.wait()

        event.accept()

    def get_threshold(self):
        return self.threshold

    def set_threshold(self, threshold):
        self.threshold = threshold
        self.sink_c.set_trigger_mode(qtgui.TRIG_MODE_AUTO, qtgui.TRIG_SLOPE_POS, self.threshold, 0, 0, "")
        self.c_escala.set_k((0.5/self.threshold))

    def get_sync_length(self):
        return self.sync_length

    def set_sync_length(self, sync_length):
        self.sync_length = sync_length

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.sink_c.set_samp_rate(self.samp_rate)
        self.sink_rx.set_samp_rate(self.samp_rate)
        self.throttle.set_sample_rate(self.samp_rate)
        self.pluto.set_samplerate(int(self.samp_rate))
        self.spectrum.set_frequency_range(0, self.samp_rate)

    def get_pluto_uri(self):
        return self.pluto_uri

    def set_pluto_uri(self, pluto_uri):
        self.pluto_uri = pluto_uri

    def get_pluto_gain(self):
        return self.pluto_gain

    def set_pluto_gain(self, pluto_gain):
        self.pluto_gain = pluto_gain
        self.pluto.set_gain(0, self.pluto_gain)

    def get_nwin(self):
        return self.nwin

    def set_nwin(self, nwin):
        self.nwin = nwin
        self.fir_c.set_taps([1.0]*int(self.nwin))
        self.fir_p.set_taps([1.0]*(int(self.nwin)+16))

    def get_min_plateau(self):
        return self.min_plateau

    def set_min_plateau(self, min_plateau):
        self.min_plateau = min_plateau

    def get_input_file(self):
        return self.input_file

    def set_input_file(self, input_file):
        self.input_file = input_file

    def get_gain(self):
        return self.gain

    def set_gain(self, gain):
        self.gain = gain

    def get_freq(self):
        return self.freq

    def set_freq(self, freq):
        self.freq = freq
        self.eq.set_frequency(self.freq)
        self.pluto.set_frequency(int(self.freq))

    def get_escala_rx(self):
        return self.escala_rx

    def set_escala_rx(self, escala_rx):
        self.escala_rx = escala_rx
        self.sink_rx.set_y_axis(0, self.escala_rx)

    def get_eq_algo(self):
        return self.eq_algo

    def set_eq_algo(self, eq_algo):
        self.eq_algo = eq_algo
        self.eq.set_algorithm(ieee802_11.Equalizer(self.eq_algo))
        self._eq_algo_callback(self.eq_algo)

    def get_delay(self):
        return self.delay

    def set_delay(self, delay):
        self.delay = delay
        self.sl_delay.set_dly(int(int(self.delay)))

    def get_bw(self):
        return self.bw

    def set_bw(self, bw):
        self.bw = bw
        self.eq.set_bandwidth(self.bw)




def main(top_block_cls=master, options=None):

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls()
    snippets_main_after_init(tb)
    tb.start()
    tb.flowgraph_started.set()

    tb.show()

    def sig_handler(sig=None, frame=None):
        tb.stop()
        tb.wait()

        Qt.QApplication.quit()

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    timer = Qt.QTimer()
    timer.start(500)
    timer.timeout.connect(lambda: None)

    qapp.exec_()

if __name__ == '__main__':
    main()
