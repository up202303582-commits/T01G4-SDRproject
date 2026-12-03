#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Master - recetor 802.11a/g/p (fonte: simulado / ficheiro / Pluto)
# GNU Radio version: 3.10.12.0

from PyQt5 import Qt
from gnuradio import qtgui
from PyQt5 import QtCore
from PyQt5.QtCore import QObject, pyqtSlot
from gnuradio import blocks
import pmt
from gnuradio import blocks, gr
from gnuradio import channels
from gnuradio.filter import firdes
from gnuradio import digital
from gnuradio import fft
from gnuradio.fft import window
from gnuradio import filter
from gnuradio import gr
import sys
import signal
from PyQt5 import Qt
from argparse import ArgumentParser
from gnuradio.eng_arg import eng_float, intx
from gnuradio import eng_notation
from gnuradio import network
import foo
import ieee802_11
import master_rx_stats as rx_stats  # embedded python block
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
    import os, sys, threading
    _stop, _wait = self.stop, self.wait
    _saiu = threading.Event()

    def _safe_stop(*a):
        # fecha pedido: esconde a janela e para o flowgraph fora da thread do Qt
        if _saiu.is_set():
            return
        _saiu.set()
        try:
            self.hide()
            self.settings.sync()
        except Exception:
            pass

        def _fecha():
            try:
                _stop()
                _wait()
            except Exception:
                pass
            for _s in (sys.stdout, sys.stderr):
                try:
                    _s.flush()
                except Exception:
                    pass
            os._exit(0)

        threading.Thread(target=_fecha, daemon=True).start()
        # rede: se o stop nao terminar em 2 s, sai na mesma e sem mensagem
        _limite = threading.Timer(2.0, lambda: os._exit(0))
        _limite.daemon = True
        _limite.start()

    def _safe_wait(*a):
        # o closeEvent chama wait() a seguir a stop(); quem sai e o fio acima
        threading.Event().wait()

    class _FiltroFecho(Qt.QObject):
        # o main() gerado pelo GRC acaba em qapp.exec_() sem stop/wait: sem isto
        # fechar a janela deixava o processo com as threads do flowgraph vivas
        def eventFilter(self, obj, ev):
            if ev.type() == Qt.QEvent.Close:
                Qt.QTimer.singleShot(0, _safe_stop)
            return False

    self.stop = _safe_stop
    self.wait = _safe_wait
    self._filtro_fecho = _FiltroFecho()
    self.installEventFilter(self._filtro_fecho)
    _app = Qt.QApplication.instance()
    if _app is not None:
        _app.aboutToQuit.connect(_safe_stop)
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
        gr.top_block.__init__(self, "Master - recetor 802.11a/g/p (fonte: simulado / ficheiro / Pluto)", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("Master - recetor 802.11a/g/p (fonte: simulado / ficheiro / Pluto)")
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
        self.pluto_gain = pluto_gain = 40
        self.payload_len = payload_len = 10
        self.pad_tail = pad_tail = 4000
        self.nwin = nwin = 48
        self.noise = noise = 0.01
        self.min_plateau = min_plateau = 2
        self.interval = interval = 500
        self.input_file = input_file = "recordings/clip_ch6_20msps.bin"
        self.gain = gain = 1
        self.freq = freq = 2.437e9
        self.escala_rx = escala_rx = 2
        self.eq_algo = eq_algo = 0
        self.encoding = encoding = 0
        self.delay = delay = 320
        self.cfo_hz = cfo_hz = 0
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
        self._noise_range = qtgui.Range(0.0, 0.6, 0.01, 0.01, 200)
        self._noise_win = qtgui.RangeWidget(self._noise_range, self.set_noise, "Ruido AWGN (V)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._noise_win, 1, 0, 1, 2)
        for r in range(1, 2):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
        self._gain_range = qtgui.Range(0.1, 100, 0.1, 1, 20)
        self._gain_win = qtgui.RangeWidget(self._gain_range, self.set_gain, "Ganho (sim: TX / ficheiro: RX)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._gain_win, 0, 4, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(4, 5):
            self.top_grid_layout.setColumnStretch(c, 1)
        self._escala_rx_range = qtgui.Range(0.05, 5, 0.05, 2, 200)
        self._escala_rx_win = qtgui.RangeWidget(self._escala_rx_range, self.set_escala_rx, "Escala Y do grafico RX", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._escala_rx_win, 3, 0, 1, 3)
        for r in range(3, 4):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 3):
            self.top_grid_layout.setColumnStretch(c, 1)
        # Create the options list
        self._encoding_options = [0, 1, 2, 3, 4, 5, 6, 7]
        # Create the labels list
        self._encoding_labels = ['BPSK 1/2', 'BPSK 3/4', 'QPSK 1/2', 'QPSK 3/4', '16QAM 1/2', '16QAM 3/4', '64QAM 2/3', '64QAM 3/4']
        # Create the combo box
        self._encoding_tool_bar = Qt.QToolBar(self)
        self._encoding_tool_bar.addWidget(Qt.QLabel("MCS do TX simulado (o RX aceita todos)" + ": "))
        self._encoding_combo_box = Qt.QComboBox()
        self._encoding_tool_bar.addWidget(self._encoding_combo_box)
        for _label in self._encoding_labels: self._encoding_combo_box.addItem(_label)
        self._encoding_callback = lambda i: Qt.QMetaObject.invokeMethod(self._encoding_combo_box, "setCurrentIndex", Qt.Q_ARG("int", self._encoding_options.index(i)))
        self._encoding_callback(self.encoding)
        self._encoding_combo_box.currentIndexChanged.connect(
            lambda i: self.set_encoding(self._encoding_options[i]))
        # Create the radio buttons
        self.top_grid_layout.addWidget(self._encoding_tool_bar, 1, 2, 1, 2)
        for r in range(1, 2):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(2, 4):
            self.top_grid_layout.setColumnStretch(c, 1)
        self._cfo_hz_range = qtgui.Range(-100000, 100000, 1000, 0, 200)
        self._cfo_hz_win = qtgui.RangeWidget(self._cfo_hz_range, self.set_cfo_hz, "CFO simulado (Hz)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._cfo_hz_win, 1, 4, 1, 2)
        for r in range(1, 2):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(4, 6):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.tsmux = blocks.tagged_stream_mux(gr.sizeof_gr_complex*1, "packet_len", 1)
        self.tsmux.set_min_output_buffer(65536)
        self.throttle = blocks.throttle( gr.sizeof_gr_complex*1, samp_rate, True, 0 if "auto" == "auto" else max( int(float(0.1) * samp_rate) if "auto" == "time" else int(0.1), 1) )
        self.sync_short = ieee802_11.sync_short(0.5, int(min_plateau), False, False)
        self.sync_long = ieee802_11.sync_long(int(sync_length), False, False)
        self.stats_sink = qtgui.number_sink(
            gr.sizeof_float,
            0,
            qtgui.NUM_GRAPH_NONE,
            4,
            None # parent
        )
        self.stats_sink.set_update_time(0.5)
        self.stats_sink.set_title("Estatisticas RX (ultimos 10 s)")

        labels = ["Detetadas", "Descodificadas", "PDR", "Tramas descodificadas", "",
            "", "", "", "", ""]
        units = ["", "", "%", "/s", "",
            "", "", "", "", ""]
        colors = [("black", "black"), ("black", "black"), ("black", "black"), ("black", "black"), ("black", "black"),
            ("black", "black"), ("black", "black"), ("black", "black"), ("black", "black"), ("black", "black")]
        factor = [1, 1, 1, 1, 1,
            1, 1, 1, 1, 1]

        for i in range(4):
            self.stats_sink.set_min(i, 0)
            self.stats_sink.set_max(i, 100)
            self.stats_sink.set_color(i, colors[i][0], colors[i][1])
            if len(labels[i]) == 0:
                self.stats_sink.set_label(i, "Data {0}".format(i))
            else:
                self.stats_sink.set_label(i, labels[i])
            self.stats_sink.set_unit(i, units[i])
            self.stats_sink.set_factor(i, factor[i])

        self.stats_sink.enable_autoscale(True)
        self._stats_sink_win = sip.wrapinstance(self.stats_sink.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._stats_sink_win, 2, 2, 1, 4)
        for r in range(2, 3):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(2, 6):
            self.top_grid_layout.setColumnStretch(c, 1)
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
        self.socket = network.socket_pdu('TCP_SERVER', '127.0.0.1', '52001', 10000, False)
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
        self.rx_stats = rx_stats.blk(janela_s=10.0, decim=20000, tag_key='wifi_start')
        self._pluto_gain_range = qtgui.Range(0, 70, 1, 40, 20)
        self._pluto_gain_win = qtgui.RangeWidget(self._pluto_gain_range, self.set_pluto_gain, "Ganho Pluto (dB)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._pluto_gain_win, 0, 5, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(5, 6):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.pcap_file = blocks.file_sink(gr.sizeof_char*1, 'cdig_80211a.pcap', False)
        self.pcap_file.set_unbuffered(True)
        self.pcap = foo.wireshark_connector(127, False)
        self.parse = ieee802_11.parse_mac(False, False)
        self.pad = foo.packet_pad2(False, False, 0.001, 500, int(pad_tail))
        self.pad.set_min_output_buffer(131072)
        self.p_eps = blocks.add_const_ff((1e-9))
        self.mult = blocks.multiply_vcc(1)
        self.msg_strobe = blocks.message_strobe(pmt.cons(pmt.PMT_NIL, pmt.init_u8vector(int(payload_len)+8, [0xAA, 0xAA, 0x03, 0x00, 0x00, 0x00, 0x88, 0xB5]+[0x41]*int(payload_len))), interval)
        self.msg_dbg = blocks.message_debug(False, gr.log_levels.info)
        self.mapper = ieee802_11.mapper(ieee802_11.Encoding(encoding), False)
        self.mapper.set_min_output_buffer(65536)
        self.mag_rx = blocks.complex_to_mag(1)
        self.mag_c = blocks.complex_to_mag(1)
        self.mag2 = blocks.complex_to_mag_squared(1)
        self.mac_tx = ieee802_11.mac([0x23, 0x23, 0x23, 0x23, 0x23, 0x23], [0x42, 0x42, 0x42, 0x42, 0x42, 0x42], [0xff, 0xff, 0xff, 0xff, 0xff, 0xff])
        self.ifft = fft.fft_vcc(64, False, tuple([1/52**.5] * 64), True, 1)
        self.ifft.set_min_output_buffer(2048)
        self.hdr_gen = digital.packet_headergenerator_bb(ieee802_11.signal_field().formatter(), "packet_len")
        self.hdr_gen.set_min_output_buffer(65536)
        self.gain_block = blocks.multiply_const_cc(gain, 1)
        self.gain_block.set_min_output_buffer(131072)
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
        self.cp = digital.ofdm_cyclic_prefixer(
            64,
            64 + 16,
            2,
            "packet_len")
        self.cp.set_min_output_buffer(131072)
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
        self.channel = channels.channel_model(
            noise_voltage=noise,
            frequency_offset=(cfo_hz/samp_rate),
            epsilon=1.0,
            taps=[1.0],
            noise_seed=0,
            block_tags=False)
        self.c_escala = blocks.multiply_const_ff((0.5/threshold))
        self.c2s_payload = ieee802_11.chunks_to_symbols()
        self.c2s_payload.set_min_output_buffer(65536)
        self.c2s_hdr = digital.chunks_to_symbols_bc([-1, 1], 1)
        self.c2s_hdr.set_min_output_buffer(65536)
        self.alloc = digital.ofdm_carrier_allocator_cvc( 64, (list(range(-26, -21)) + list(range(-20, -7)) + list(range(-6, 0)) + list(range(1, 7)) + list(range(8, 21)) + list(range(22, 27)),), ((-21, -7, 7, 21),), ((1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (1, 1, 1, -1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1),
         (-1, -1, -1, 1)), ((0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (-1.4719601443879746-1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (-1.4719601443879746-1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (-1.4719601443879746-1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          (-1.4719601443879746-1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (-1.4719601443879746-1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0),
         (0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (-1.4719601443879746-1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (-1.4719601443879746-1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (-1.4719601443879746-1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          (-1.4719601443879746-1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (-1.4719601443879746-1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          (1.4719601443879746+1.4719601443879746j),
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0,
          0.0),
         (0,
          0j,
          0,
          0j,
          0,
          0j,
          -1,
          1j,
          -1,
          1j,
          -1,
          1j,
          -1,
          (-0-1j),
          1,
          1j,
          1,
          (-0-1j),
          -1,
          1j,
          1,
          1j,
          1,
          1j,
          1,
          1j,
          -1,
          -1j,
          1,
          (-0-1j),
          -1,
          1j,
          0,
          (-0-1j),
          1,
          -1j,
          1,
          (-0-1j),
          1,
          1j,
          -1,
          (-0-1j),
          1,
          -1j,
          -1,
          1j,
          1,
          1j,
          1,
          1j,
          1,
          1j,
          -1,
          (-0-1j),
          1,
          1j,
          1,
          (-0-1j),
          -1,
          0j,
          0,
          0j,
          0,
          0j),
         (0,
          0,
          0,
          0,
          0,
          0,
          1,
          1,
          -1,
          -1,
          1,
          1,
          -1,
          1,
          -1,
          1,
          1,
          1,
          1,
          1,
          1,
          -1,
          -1,
          1,
          1,
          -1,
          1,
          -1,
          1,
          1,
          1,
          1,
          0,
          1,
          -1,
          -1,
          1,
          1,
          -1,
          1,
          -1,
          1,
          -1,
          -1,
          -1,
          -1,
          -1,
          1,
          1,
          -1,
          -1,
          1,
          -1,
          1,
          -1,
          1,
          1,
          1,
          1,
          0,
          0,
          0,
          0,
          0)), "packet_len", True)
        self.alloc.set_min_output_buffer(2048)


        ##################################################
        # Connections
        ##################################################
        self.msg_connect((self.decode, 'out'), (self.msg_dbg, 'print'))
        self.msg_connect((self.decode, 'out'), (self.parse, 'in'))
        self.msg_connect((self.decode, 'out'), (self.pcap, 'in'))
        self.msg_connect((self.decode, 'out'), (self.rx_stats, 'decoded'))
        self.msg_connect((self.eq, 'symbols'), (self.const_post, 'in'))
        self.msg_connect((self.mac_tx, 'phy out'), (self.mapper, 'in'))
        self.msg_connect((self.msg_strobe, 'strobe'), (self.mac_tx, 'app in'))
        self.msg_connect((self.parse, 'out'), (self.socket, 'pdus'))
        self.connect((self.alloc, 0), (self.ifft, 0))
        self.connect((self.c2s_hdr, 0), (self.tsmux, 0))
        self.connect((self.c2s_payload, 0), (self.tsmux, 1))
        self.connect((self.c_escala, 0), (self.sync_short, 2))
        self.connect((self.channel, 0), (self.throttle, 0))
        self.connect((self.conj, 0), (self.mult, 1))
        self.connect((self.cp, 0), (self.pad, 0))
        self.connect((self.d16, 0), (self.conj, 0))
        self.connect((self.div, 0), (self.c_escala, 0))
        self.connect((self.div, 0), (self.sink_c, 0))
        self.connect((self.eq, 0), (self.decode, 0))
        self.connect((self.fft_rx, 0), (self.eq, 0))
        self.connect((self.fir_c, 0), (self.mag_c, 0))
        self.connect((self.fir_c, 0), (self.sync_short, 1))
        self.connect((self.fir_p, 0), (self.p_eps, 0))
        self.connect((self.gain_block, 0), (self.channel, 0))
        self.connect((self.hdr_gen, 0), (self.c2s_hdr, 0))
        self.connect((self.ifft, 0), (self.cp, 0))
        self.connect((self.mag2, 0), (self.fir_p, 0))
        self.connect((self.mag_c, 0), (self.div, 0))
        self.connect((self.mag_rx, 0), (self.sink_rx, 0))
        self.connect((self.mapper, 0), (self.c2s_payload, 0))
        self.connect((self.mapper, 0), (self.hdr_gen, 0))
        self.connect((self.mult, 0), (self.fir_c, 0))
        self.connect((self.p_eps, 0), (self.div, 1))
        self.connect((self.pad, 0), (self.gain_block, 0))
        self.connect((self.pcap, 0), (self.pcap_file, 0))
        self.connect((self.rx_stats, 1), (self.stats_sink, 1))
        self.connect((self.rx_stats, 2), (self.stats_sink, 2))
        self.connect((self.rx_stats, 0), (self.stats_sink, 0))
        self.connect((self.rx_stats, 3), (self.stats_sink, 3))
        self.connect((self.s2v, 0), (self.fft_rx, 0))
        self.connect((self.sl_delay, 0), (self.sync_long, 1))
        self.connect((self.sync_long, 0), (self.s2v, 0))
        self.connect((self.sync_short, 0), (self.rx_stats, 0))
        self.connect((self.sync_short, 0), (self.sl_delay, 0))
        self.connect((self.sync_short, 0), (self.sync_long, 0))
        self.connect((self.throttle, 0), (self.d16, 0))
        self.connect((self.throttle, 0), (self.mag2, 0))
        self.connect((self.throttle, 0), (self.mag_rx, 0))
        self.connect((self.throttle, 0), (self.mult, 0))
        self.connect((self.throttle, 0), (self.spectrum, 0))
        self.connect((self.throttle, 0), (self.sync_short, 0))
        self.connect((self.tsmux, 0), (self.alloc, 0))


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
        self.channel.set_frequency_offset((self.cfo_hz/self.samp_rate))
        self.spectrum.set_frequency_range(0, self.samp_rate)

    def get_pluto_gain(self):
        return self.pluto_gain

    def set_pluto_gain(self, pluto_gain):
        self.pluto_gain = pluto_gain

    def get_payload_len(self):
        return self.payload_len

    def set_payload_len(self, payload_len):
        self.payload_len = payload_len
        self.msg_strobe.set_msg(pmt.cons(pmt.PMT_NIL, pmt.init_u8vector(int(self.payload_len)+8, [0xAA, 0xAA, 0x03, 0x00, 0x00, 0x00, 0x88, 0xB5]+[0x41]*int(self.payload_len))))

    def get_pad_tail(self):
        return self.pad_tail

    def set_pad_tail(self, pad_tail):
        self.pad_tail = pad_tail

    def get_nwin(self):
        return self.nwin

    def set_nwin(self, nwin):
        self.nwin = nwin
        self.fir_c.set_taps([1.0]*int(self.nwin))
        self.fir_p.set_taps([1.0]*(int(self.nwin)+16))

    def get_noise(self):
        return self.noise

    def set_noise(self, noise):
        self.noise = noise
        self.channel.set_noise_voltage(self.noise)

    def get_min_plateau(self):
        return self.min_plateau

    def set_min_plateau(self, min_plateau):
        self.min_plateau = min_plateau

    def get_interval(self):
        return self.interval

    def set_interval(self, interval):
        self.interval = interval
        self.msg_strobe.set_period(self.interval)

    def get_input_file(self):
        return self.input_file

    def set_input_file(self, input_file):
        self.input_file = input_file

    def get_gain(self):
        return self.gain

    def set_gain(self, gain):
        self.gain = gain
        self.gain_block.set_k(self.gain)

    def get_freq(self):
        return self.freq

    def set_freq(self, freq):
        self.freq = freq
        self.eq.set_frequency(self.freq)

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

    def get_encoding(self):
        return self.encoding

    def set_encoding(self, encoding):
        self.encoding = encoding
        self._encoding_callback(self.encoding)
        self.mapper.set_encoding(ieee802_11.Encoding(self.encoding))

    def get_delay(self):
        return self.delay

    def set_delay(self, delay):
        self.delay = delay
        self.sl_delay.set_dly(int(int(self.delay)))

    def get_cfo_hz(self):
        return self.cfo_hz

    def set_cfo_hz(self, cfo_hz):
        self.cfo_hz = cfo_hz
        self.channel.set_frequency_offset((self.cfo_hz/self.samp_rate))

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
