#!/usr/bin/env python3
# -*- coding: utf-8 -*-

#
# SPDX-License-Identifier: GPL-3.0
#
# GNU Radio Python Flow Graph
# Title: Semana 5 - PlutoSDR over the air
# GNU Radio version: 3.10.12.0

from PyQt5 import Qt
from gnuradio import qtgui
from PyQt5 import QtCore
from PyQt5.QtCore import QObject, pyqtSlot
from gnuradio import blocks
import pmt
from gnuradio import blocks, gr
from gnuradio import digital
from gnuradio import fft
from gnuradio import channels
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
from gnuradio import network
import demo_s5_pluto_phase_probe as phase_probe  # embedded python block
import foo
import ieee802_11
import numpy as np
import sip
import threading



class demo_s5_pluto(gr.top_block, Qt.QWidget):

    def __init__(self):
        gr.top_block.__init__(self, "Semana 5 - PlutoSDR over the air", catch_exceptions=True)
        Qt.QWidget.__init__(self)
        self.setWindowTitle("Semana 5 - PlutoSDR over the air")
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

        self.settings = Qt.QSettings("gnuradio/flowgraphs", "demo_s5_pluto")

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
        self.payload_len = payload_len = 100
        self.ltf_freq = ltf_freq = [0]*6 + [1, 1, -1, -1, 1, 1, -1, 1, -1, 1, 1, 1, 1, 1, 1, -1, -1, 1, 1, -1, 1, -1, 1, 1, 1, 1, 0, 1, -1, -1, 1, 1, -1, 1, -1, 1, -1, -1, -1, -1, -1, 1, 1, -1, -1, 1, -1, 1, -1, 1, 1, 1, 1] + [0]*5
        self.encoding = encoding = 0
        self.threshold = threshold = 0.56
        self.sync_length = sync_length = 320
        self.sfo_ppm = sfo_ppm = 0
        self.samp_rate = samp_rate = 5000000
        self.res_hz = res_hz = 0
        self.pad_tail = pad_tail = 4000
        self.nwin = nwin = 48
        self.nsym_frame = nsym_frame = int(np.ceil((16 + 8*(int(payload_len) + 28) + 6) / [24, 36, 48, 72, 96, 144, 192, 216][int(encoding)]))
        self.noise = noise = 0.05
        self.min_plateau = min_plateau = 40
        self.ltf_taps = ltf_taps = (np.conj(np.fft.ifft(np.fft.ifftshift(ltf_freq))[::-1]) / np.linalg.norm(np.fft.ifft(np.fft.ifftshift(ltf_freq)))).tolist()
        self.interval = interval = 100
        self.gain = gain = 0.3
        self.freq = freq = 2.437e9
        self.delay_offset = delay_offset = 0
        self.delay = delay = 320
        self.cfo_hz = cfo_hz = 0
        self.tx_att = tx_att = 20.0
        self.bw = bw = 5e6
        self.algo = algo = 0

        ##################################################
        # Blocks
        ##################################################

        self._threshold_range = qtgui.Range(0.2, 0.95, 0.01, 0.56, 20)
        self._threshold_win = qtgui.RangeWidget(self._threshold_range, self.set_threshold, "Threshold", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._threshold_win, 1, 2, 1, 1)
        for r in range(1, 2):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(2, 3):
            self.top_grid_layout.setColumnStretch(c, 1)
        self._res_hz_range = qtgui.Range(-20000, 20000, 100, 0, 20)
        self._res_hz_win = qtgui.RangeWidget(self._res_hz_range, self.set_res_hz, "Residual CFO (Hz)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._res_hz_win, 0, 3, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(3, 4):
            self.top_grid_layout.setColumnStretch(c, 1)
        self._payload_len_range = qtgui.Range(10, 1500, 10, 100, 20)
        self._payload_len_win = qtgui.RangeWidget(self._payload_len_range, self.set_payload_len, "Payload (B)", "counter_slider", int, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._payload_len_win, 1, 3, 1, 1)
        for r in range(1, 2):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(3, 4):
            self.top_grid_layout.setColumnStretch(c, 1)
        self._gain_range = qtgui.Range(0.002, 1.0, 0.002, 0.3, 20)
        self._gain_win = qtgui.RangeWidget(self._gain_range, self.set_gain, "Ganho RX", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._gain_win, 0, 2, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(2, 3):
            self.top_grid_layout.setColumnStretch(c, 1)
        # Create the options list
        self._encoding_options = [0, 1, 2, 3, 4, 5, 6, 7]
        # Create the labels list
        self._encoding_labels = ['BPSK 1/2', 'BPSK 3/4', 'QPSK 1/2', 'QPSK 3/4', '16QAM 1/2', '16QAM 3/4', '64QAM 2/3', '64QAM 3/4']
        # Create the combo box
        self._encoding_tool_bar = Qt.QToolBar(self)
        self._encoding_tool_bar.addWidget(Qt.QLabel("MCS" + ": "))
        self._encoding_combo_box = Qt.QComboBox()
        self._encoding_tool_bar.addWidget(self._encoding_combo_box)
        for _label in self._encoding_labels: self._encoding_combo_box.addItem(_label)
        self._encoding_callback = lambda i: Qt.QMetaObject.invokeMethod(self._encoding_combo_box, "setCurrentIndex", Qt.Q_ARG("int", self._encoding_options.index(i)))
        self._encoding_callback(self.encoding)
        self._encoding_combo_box.currentIndexChanged.connect(
            lambda i: self.set_encoding(self._encoding_options[i]))
        # Create the radio buttons
        self.top_grid_layout.addWidget(self._encoding_tool_bar, 0, 0, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 1):
            self.top_grid_layout.setColumnStretch(c, 1)
        self._delay_offset_range = qtgui.Range((-32), 32, 1, 0, 20)
        self._delay_offset_win = qtgui.RangeWidget(self._delay_offset_range, self.set_delay_offset, "Delay - sync_length", "counter_slider", int, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._delay_offset_win, 1, 4, 1, 1)
        for r in range(1, 2):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(4, 5):
            self.top_grid_layout.setColumnStretch(c, 1)
        # Create the options list
        self._algo_options = [0, 1, 2, 3]
        # Create the labels list
        self._algo_labels = ['LS', 'LMS', 'COMB', 'STA']
        # Create the combo box
        self._algo_tool_bar = Qt.QToolBar(self)
        self._algo_tool_bar.addWidget(Qt.QLabel("Equalizador" + ": "))
        self._algo_combo_box = Qt.QComboBox()
        self._algo_tool_bar.addWidget(self._algo_combo_box)
        for _label in self._algo_labels: self._algo_combo_box.addItem(_label)
        self._algo_callback = lambda i: Qt.QMetaObject.invokeMethod(self._algo_combo_box, "setCurrentIndex", Qt.Q_ARG("int", self._algo_options.index(i)))
        self._algo_callback(self.algo)
        self._algo_combo_box.currentIndexChanged.connect(
            lambda i: self.set_algo(self._algo_options[i]))
        # Create the radio buttons
        self.top_grid_layout.addWidget(self._algo_tool_bar, 1, 0, 1, 1)
        for r in range(1, 2):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 1):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.v2s_raw = blocks.vector_to_stream(gr.sizeof_gr_complex*1, 48)
        self.v2s_corr = blocks.vector_to_stream(gr.sizeof_gr_complex*1, 48)
        self.tsmux = blocks.tagged_stream_mux(gr.sizeof_gr_complex*1, "packet_len", 1)
        self.tsmux.set_min_output_buffer(65536)
        self.tag_dbg_short = blocks.tag_debug(gr.sizeof_gr_complex*1, "short", "wifi_start")
        self.tag_dbg_short.set_display(True)
        self.tag_dbg_long = blocks.tag_debug(gr.sizeof_gr_complex*1, "long", "wifi_start")
        self.tag_dbg_long.set_display(True)
        self.sync_short = ieee802_11.sync_short(threshold, int(min_plateau), False, False)
        self.sync_long = ieee802_11.sync_long(int(sync_length), False, False)
        self.sqrt_p64 = blocks.transcendental('sqrt', "float")
        self.socket = network.socket_pdu('TCP_SERVER', '127.0.0.1', '52001', 10000, False)
        self.sl_delay = blocks.delay(gr.sizeof_gr_complex*1, (int(sync_length) + int(delay_offset)))
        self.sink_rx = qtgui.time_sink_f(
            8192, #size
            samp_rate, #samp_rate
            "RX - |sinal recebido| (tempo)", #name
            1, #number of inputs
            None # parent
        )
        self.sink_rx.set_update_time(0.10)
        self.sink_rx.set_y_axis(0, 2)

        self.sink_rx.set_y_label('|rx|', "")

        self.sink_rx.enable_tags(True)
        self.sink_rx.set_trigger_mode(qtgui.TRIG_MODE_AUTO, qtgui.TRIG_SLOPE_POS, 0.1, 0, 0, "")
        self.sink_rx.enable_autoscale(True)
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
        self.top_grid_layout.addWidget(self._sink_rx_win, 2, 0, 2, 3)
        for r in range(2, 4):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 3):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.sink_long = qtgui.time_sink_f(
            1024, #size
            samp_rate, #samp_rate
            "c_long[n] - correlacao com o LTF (filtro adaptado)", #name
            1, #number of inputs
            None # parent
        )
        self.sink_long.set_update_time(0.10)
        self.sink_long.set_y_axis(0, 1.1)

        self.sink_long.set_y_label('c_long', "")

        self.sink_long.enable_tags(True)
        self.sink_long.set_trigger_mode(qtgui.TRIG_MODE_NORM, qtgui.TRIG_SLOPE_POS, 0.8, 20e-6, 0, "")
        self.sink_long.enable_autoscale(False)
        self.sink_long.enable_grid(True)
        self.sink_long.enable_axis_labels(True)
        self.sink_long.enable_control_panel(False)
        self.sink_long.enable_stem_plot(False)

        self.sink_long.disable_legend()

        labels = ['c_long[n]', 'Signal 2', 'Signal 3', 'Signal 4', 'Signal 5',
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
                self.sink_long.set_line_label(i, "Data {0}".format(i))
            else:
                self.sink_long.set_line_label(i, labels[i])
            self.sink_long.set_line_width(i, widths[i])
            self.sink_long.set_line_color(i, colors[i])
            self.sink_long.set_line_style(i, styles[i])
            self.sink_long.set_line_marker(i, markers[i])
            self.sink_long.set_line_alpha(i, alphas[i])

        self._sink_long_win = sip.wrapinstance(self.sink_long.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._sink_long_win, 4, 0, 3, 1)
        for r in range(4, 7):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 1):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.sink_c = qtgui.time_sink_f(
            1024, #size
            samp_rate, #samp_rate
            "c[n] - correlacao normalizada", #name
            1, #number of inputs
            None # parent
        )
        self.sink_c.set_update_time(0.10)
        self.sink_c.set_y_axis(0, 1.1)

        self.sink_c.set_y_label('|a|/p', "")

        self.sink_c.enable_tags(True)
        self.sink_c.set_trigger_mode(qtgui.TRIG_MODE_AUTO, qtgui.TRIG_SLOPE_POS, 0.56, 0, 0, "")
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
        self.top_grid_layout.addWidget(self._sink_c_win, 2, 3, 2, 3)
        for r in range(2, 4):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(3, 6):
            self.top_grid_layout.setColumnStretch(c, 1)
        self._sfo_ppm_range = qtgui.Range(0, 200, 5, 0, 20)
        self._sfo_ppm_win = qtgui.RangeWidget(self._sfo_ppm_range, self.set_sfo_ppm, "SFO (ppm)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._sfo_ppm_win, 0, 4, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(4, 5):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.s2v = blocks.stream_to_vector(gr.sizeof_gr_complex*1, 64)
        self.res_rot = blocks.rotator_cc((2*np.pi*res_hz/samp_rate*80/64), False)
        self.pluto_uri = iio.get_pluto_uri()  # find the Pluto once (its USB address changes)
        self.pluto_source = iio.fmcomms2_source_fc32(self.pluto_uri, [True, True], 32768)
        self.pluto_source.set_len_tag_key('')
        self.pluto_source.set_frequency(int(freq))
        self.pluto_source.set_samplerate(int(samp_rate))
        self.pluto_source.set_gain_mode(0, 'manual')
        self.pluto_source.set_gain(0, 40)
        self.pluto_source.set_quadrature(True)
        self.pluto_source.set_rfdc(True)
        self.pluto_source.set_bbdc(True)
        self.pluto_source.set_filter_params('Auto', '', 0, 0)
        # Week 5 Exp 4 on the Pluto: sample-clock offset applied in software at the RX input
        if sfo_ppm:
            self.rx_sfo = channels.channel_model(noise_voltage=0.0, frequency_offset=0.0,
                                                 epsilon=1.0 + sfo_ppm*1e-6, taps=[1.0+0j],
                                                 noise_seed=0, block_tags=False)
            self.rx_in = self.rx_sfo
        else:
            self.rx_in = self.pluto_source
        self.pluto_sink = iio.fmcomms2_sink_fc32(self.pluto_uri, [True, True], int(4901 + 80*nsym_frame), False)  # one buffer = one padded frame
        self.pluto_sink.set_len_tag_key('packet_len')
        self.pluto_sink.set_bandwidth(int(samp_rate))
        self.pluto_sink.set_frequency(int(freq + cfo_hz))  # Week 3 on the Pluto: cfo_hz = TX LO offset = real carrier offset
        self.pluto_sink.set_samplerate(int(samp_rate))
        self.pluto_sink.set_attenuation(0, float(tx_att))
        self.pluto_sink.set_filter_params('Auto', '', 0, 0)
        self.phase_probe = phase_probe.blk(nsym=nsym_frame)
        self.pcap_file = blocks.file_sink(gr.sizeof_char*1, 'cdig_80211a.pcap', False)
        self.pcap_file.set_unbuffered(True)
        self.pcap = foo.wireshark_connector(127, False)
        self.parse = ieee802_11.parse_mac(True, False)
        self.pad = foo.packet_pad2(False, False, 0.001, 500, int(pad_tail))
        self.pad.set_min_output_buffer(65536)
        self._noise_range = qtgui.Range(0.0, 0.6, 0.01, 0.05, 20)
        self._noise_win = qtgui.RangeWidget(self._noise_range, self.set_noise, "Ruido (V)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._noise_win, 0, 1, 1, 1)
        for r in range(0, 1):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(1, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.mult = blocks.multiply_vcc(1)
        self.msg_strobe = blocks.message_strobe(pmt.cons(pmt.PMT_NIL, pmt.init_u8vector(int(payload_len), [0x41]*int(payload_len))), interval)
        self.msg_dbg = blocks.message_debug(False, gr.log_levels.info)
        self.mf_ltf = filter.fir_filter_ccc(1, ltf_taps)
        self.mf_ltf.declare_sample_delay(0)
        self.mapper = ieee802_11.mapper(ieee802_11.Encoding(encoding), False)
        self.mapper.set_min_output_buffer(65536)
        self.mag_rx = blocks.complex_to_mag(1)
        self.mag_mf = blocks.complex_to_mag(1)
        self.mag_c = blocks.complex_to_mag(1)
        self.mag2 = blocks.complex_to_mag_squared(1)
        self.mac_tx = ieee802_11.mac([0x23, 0x23, 0x23, 0x23, 0x23, 0x23], [0x42, 0x42, 0x42, 0x42, 0x42, 0x42], [0xff, 0xff, 0xff, 0xff, 0xff, 0xff])
        self.ma_p64 = blocks.moving_average_ff(64, 1, 4000, 1)
        self.ma_p = blocks.moving_average_ff((int(nwin) + 16), 1, 4000, 1)
        self.ma_c = blocks.moving_average_cc(int(nwin), 1, 4000, 1)
        self.ifft = fft.fft_vcc(64, False, tuple([1/52**.5] * 64), True, 1)
        self.ifft.set_min_output_buffer(1024)
        self.hdr_gen = digital.packet_headergenerator_bb(ieee802_11.signal_field().formatter(), "packet_len")
        self.hdr_gen.set_min_output_buffer(65536)
        self.gain_block = blocks.multiply_const_cc(gain, 1)
        self.fft_rx = fft.fft_vcc(64, True, window.rectangular(64), True, 1)
        self.eq = ieee802_11.frame_equalizer(ieee802_11.Equalizer(algo), freq, bw, False, False)
        self.div_long = blocks.divide_ff(1)
        self.div = blocks.divide_ff(1)
        self.decode = ieee802_11.decode_mac(True, False)
        self.d16 = blocks.delay(gr.sizeof_gr_complex*1, 16)
        self.cp = digital.ofdm_cyclic_prefixer(
            64,
            64 + 16,
            2,
            "packet_len")
        self.cp.set_min_output_buffer(65536)
        self.const_raw = qtgui.const_sink_c(
            480, #size
            "Sem correcao de fase (Y/H)", #name
            1, #number of inputs
            None # parent
        )
        self.const_raw.set_update_time(0.10)
        self.const_raw.set_y_axis((-1.6), 1.6)
        self.const_raw.set_x_axis((-1.6), 1.6)
        self.const_raw.set_trigger_mode(qtgui.TRIG_MODE_FREE, qtgui.TRIG_SLOPE_POS, 0.0, 0, "")
        self.const_raw.enable_autoscale(False)
        self.const_raw.enable_grid(False)
        self.const_raw.enable_axis_labels(True)

        self.const_raw.disable_legend()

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
                self.const_raw.set_line_label(i, "Data {0}".format(i))
            else:
                self.const_raw.set_line_label(i, labels[i])
            self.const_raw.set_line_width(i, widths[i])
            self.const_raw.set_line_color(i, colors[i])
            self.const_raw.set_line_style(i, styles[i])
            self.const_raw.set_line_marker(i, markers[i])
            self.const_raw.set_line_alpha(i, alphas[i])

        self._const_raw_win = sip.wrapinstance(self.const_raw.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._const_raw_win, 7, 0, 3, 2)
        for r in range(7, 10):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(0, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.const_post = qtgui.const_sink_c(
            256, #size
            "Constelacao pos-equalizer (48 dados)", #name
            0, #number of inputs
            None # parent
        )
        self.const_post.set_update_time(0.10)
        self.const_post.set_y_axis((-2), 2)
        self.const_post.set_x_axis((-2), 2)
        self.const_post.set_trigger_mode(qtgui.TRIG_MODE_FREE, qtgui.TRIG_SLOPE_POS, 0.0, 0, "")
        self.const_post.enable_autoscale(True)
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
        self.top_grid_layout.addWidget(self._const_post_win, 4, 1, 3, 4)
        for r in range(4, 7):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(1, 5):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.const_corr = qtgui.const_sink_c(
            480, #size
            "Com correcao de fase (Y/H * e^-j beta)", #name
            1, #number of inputs
            None # parent
        )
        self.const_corr.set_update_time(0.10)
        self.const_corr.set_y_axis((-1.6), 1.6)
        self.const_corr.set_x_axis((-1.6), 1.6)
        self.const_corr.set_trigger_mode(qtgui.TRIG_MODE_FREE, qtgui.TRIG_SLOPE_POS, 0.0, 0, "")
        self.const_corr.enable_autoscale(False)
        self.const_corr.enable_grid(False)
        self.const_corr.enable_axis_labels(True)

        self.const_corr.disable_legend()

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
                self.const_corr.set_line_label(i, "Data {0}".format(i))
            else:
                self.const_corr.set_line_label(i, labels[i])
            self.const_corr.set_line_width(i, widths[i])
            self.const_corr.set_line_color(i, colors[i])
            self.const_corr.set_line_style(i, styles[i])
            self.const_corr.set_line_marker(i, markers[i])
            self.const_corr.set_line_alpha(i, alphas[i])

        self._const_corr_win = sip.wrapinstance(self.const_corr.qwidget(), Qt.QWidget)
        self.top_grid_layout.addWidget(self._const_corr_win, 7, 2, 3, 3)
        for r in range(7, 10):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(2, 5):
            self.top_grid_layout.setColumnStretch(c, 1)
        self.conj = blocks.conjugate_cc()
        self._cfo_hz_range = qtgui.Range(-300000, 300000, 5000, 0, 20)
        self._cfo_hz_win = qtgui.RangeWidget(self._cfo_hz_range, self.set_cfo_hz, "CFO (Hz)", "counter_slider", float, QtCore.Qt.Horizontal)
        self.top_grid_layout.addWidget(self._cfo_hz_win, 1, 1, 1, 1)
        for r in range(1, 2):
            self.top_grid_layout.setRowStretch(r, 1)
        for c in range(1, 2):
            self.top_grid_layout.setColumnStretch(c, 1)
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
        self.alloc.set_min_output_buffer(1024)


        ##################################################
        # Connections
        ##################################################
        self.msg_connect((self.decode, 'out'), (self.msg_dbg, 'print'))
        self.msg_connect((self.decode, 'out'), (self.parse, 'in'))
        self.msg_connect((self.eq, 'symbols'), (self.const_post, 'in'))
        self.msg_connect((self.mac_tx, 'phy out'), (self.mapper, 'in'))
        self.msg_connect((self.msg_strobe, 'strobe'), (self.mac_tx, 'app in'))
        self.msg_connect((self.parse, 'out'), (self.pcap, 'in'))
        self.msg_connect((self.parse, 'out'), (self.socket, 'pdus'))
        self.connect((self.alloc, 0), (self.ifft, 0))
        self.connect((self.c2s_hdr, 0), (self.tsmux, 0))
        self.connect((self.c2s_payload, 0), (self.tsmux, 1))
        self.connect((self.conj, 0), (self.mult, 1))
        self.connect((self.cp, 0), (self.pad, 0))
        self.connect((self.d16, 0), (self.conj, 0))
        self.connect((self.div, 0), (self.sink_c, 0))
        self.connect((self.div, 0), (self.sync_short, 2))
        self.connect((self.div_long, 0), (self.sink_long, 0))
        self.connect((self.eq, 0), (self.decode, 0))
        self.connect((self.fft_rx, 0), (self.eq, 0))
        self.connect((self.fft_rx, 0), (self.phase_probe, 0))
        self.connect((self.gain_block, 0), (self.pluto_sink, 0))
        self.connect((self.hdr_gen, 0), (self.c2s_hdr, 0))
        self.connect((self.ifft, 0), (self.cp, 0))
        self.connect((self.ma_c, 0), (self.mag_c, 0))
        self.connect((self.ma_c, 0), (self.sync_short, 1))
        self.connect((self.ma_p, 0), (self.div, 1))
        self.connect((self.ma_p64, 0), (self.sqrt_p64, 0))
        self.connect((self.mag2, 0), (self.ma_p, 0))
        self.connect((self.mag2, 0), (self.ma_p64, 0))
        self.connect((self.mag_c, 0), (self.div, 0))
        self.connect((self.mag_mf, 0), (self.div_long, 0))
        self.connect((self.mag_rx, 0), (self.sink_rx, 0))
        self.connect((self.mapper, 0), (self.c2s_payload, 0))
        self.connect((self.mapper, 0), (self.hdr_gen, 0))
        self.connect((self.mf_ltf, 0), (self.mag_mf, 0))
        self.connect((self.mult, 0), (self.ma_c, 0))
        self.connect((self.pad, 0), (self.gain_block, 0))
        self.connect((self.pcap, 0), (self.pcap_file, 0))
        self.connect((self.phase_probe, 1), (self.v2s_corr, 0))
        self.connect((self.phase_probe, 0), (self.v2s_raw, 0))
        self.connect((self.rx_in, 0), (self.d16, 0))
        self.connect((self.rx_in, 0), (self.mag2, 0))
        self.connect((self.rx_in, 0), (self.mag_rx, 0))
        self.connect((self.rx_in, 0), (self.mf_ltf, 0))
        self.connect((self.rx_in, 0), (self.mult, 0))
        self.connect((self.rx_in, 0), (self.sync_short, 0))
        if sfo_ppm: self.connect((self.pluto_source, 0), (self.rx_sfo, 0))
        self.connect((self.res_rot, 0), (self.s2v, 0))
        self.connect((self.s2v, 0), (self.fft_rx, 0))
        self.connect((self.sl_delay, 0), (self.sync_long, 1))
        self.connect((self.sqrt_p64, 0), (self.div_long, 1))
        self.connect((self.sync_long, 0), (self.res_rot, 0))
        self.connect((self.sync_long, 0), (self.tag_dbg_long, 0))
        self.connect((self.sync_short, 0), (self.sl_delay, 0))
        self.connect((self.sync_short, 0), (self.sync_long, 0))
        self.connect((self.sync_short, 0), (self.tag_dbg_short, 0))
        self.connect((self.tsmux, 0), (self.alloc, 0))
        self.connect((self.v2s_corr, 0), (self.const_corr, 0))
        self.connect((self.v2s_raw, 0), (self.const_raw, 0))


    def closeEvent(self, event):
        self.settings = Qt.QSettings("gnuradio/flowgraphs", "demo_s5_pluto")
        self.settings.setValue("geometry", self.saveGeometry())
        self.stop()
        self.wait()

        event.accept()

    def get_payload_len(self):
        return self.payload_len

    def set_payload_len(self, payload_len):
        self.payload_len = payload_len
        self.set_nsym_frame(int(np.ceil((16 + 8*(int(self.payload_len) + 28) + 6) / [24, 36, 48, 72, 96, 144, 192, 216][int(self.encoding)])))
        self.msg_strobe.set_msg(pmt.cons(pmt.PMT_NIL, pmt.init_u8vector(int(self.payload_len), [0x41]*int(self.payload_len))))

    def get_ltf_freq(self):
        return self.ltf_freq

    def set_ltf_freq(self, ltf_freq):
        self.ltf_freq = ltf_freq
        self.set_ltf_taps((np.conj(np.fft.ifft(np.fft.ifftshift(self.ltf_freq))[::-1]) / np.linalg.norm(np.fft.ifft(np.fft.ifftshift(self.ltf_freq)))).tolist())

    def get_encoding(self):
        return self.encoding

    def set_encoding(self, encoding):
        self.encoding = encoding
        self._encoding_callback(self.encoding)
        self.set_nsym_frame(int(np.ceil((16 + 8*(int(self.payload_len) + 28) + 6) / [24, 36, 48, 72, 96, 144, 192, 216][int(self.encoding)])))
        self.mapper.set_encoding(ieee802_11.Encoding(self.encoding))

    def get_threshold(self):
        return self.threshold

    def set_threshold(self, threshold):
        self.threshold = threshold

    def get_sync_length(self):
        return self.sync_length

    def set_sync_length(self, sync_length):
        self.sync_length = sync_length
        self.sl_delay.set_dly(int((int(self.sync_length) + int(self.delay_offset))))

    def get_sfo_ppm(self):
        return self.sfo_ppm

    def set_sfo_ppm(self, sfo_ppm):
        self.sfo_ppm = sfo_ppm

    def get_samp_rate(self):
        return self.samp_rate

    def set_samp_rate(self, samp_rate):
        self.samp_rate = samp_rate
        self.pluto_sink.set_bandwidth(int(self.samp_rate))
        self.pluto_sink.set_samplerate(int(self.samp_rate))
        self.pluto_source.set_samplerate(int(self.samp_rate))
        self.res_rot.set_phase_inc((2*np.pi*self.res_hz/self.samp_rate*80/64))
        self.sink_c.set_samp_rate(self.samp_rate)
        self.sink_long.set_samp_rate(self.samp_rate)
        self.sink_rx.set_samp_rate(self.samp_rate)

    def get_res_hz(self):
        return self.res_hz

    def set_res_hz(self, res_hz):
        self.res_hz = res_hz
        self.res_rot.set_phase_inc((2*np.pi*self.res_hz/self.samp_rate*80/64))

    def get_pad_tail(self):
        return self.pad_tail

    def set_pad_tail(self, pad_tail):
        self.pad_tail = pad_tail

    def get_nwin(self):
        return self.nwin

    def set_nwin(self, nwin):
        self.nwin = nwin
        self.ma_c.set_length_and_scale(int(self.nwin), 1)
        self.ma_p.set_length_and_scale((int(self.nwin) + 16), 1)

    def get_nsym_frame(self):
        return self.nsym_frame

    def set_nsym_frame(self, nsym_frame):
        self.nsym_frame = nsym_frame
        self.phase_probe.nsym = self.nsym_frame

    def get_noise(self):
        return self.noise

    def set_noise(self, noise):
        self.noise = noise

    def get_min_plateau(self):
        return self.min_plateau

    def set_min_plateau(self, min_plateau):
        self.min_plateau = min_plateau

    def get_ltf_taps(self):
        return self.ltf_taps

    def set_ltf_taps(self, ltf_taps):
        self.ltf_taps = ltf_taps
        self.mf_ltf.set_taps(self.ltf_taps)

    def get_interval(self):
        return self.interval

    def set_interval(self, interval):
        self.interval = interval
        self.msg_strobe.set_period(self.interval)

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
        self.pluto_sink.set_frequency(int(self.freq + self.cfo_hz))
        self.pluto_source.set_frequency(int(self.freq))

    def get_delay_offset(self):
        return self.delay_offset

    def set_delay_offset(self, delay_offset):
        self.delay_offset = delay_offset
        self.sl_delay.set_dly(int((int(self.sync_length) + int(self.delay_offset))))

    def get_delay(self):
        return self.delay

    def set_delay(self, delay):
        self.delay = delay

    def get_cfo_hz(self):
        return self.cfo_hz

    def set_cfo_hz(self, cfo_hz):
        self.cfo_hz = cfo_hz

    def get_bw(self):
        return self.bw

    def set_bw(self, bw):
        self.bw = bw
        self.eq.set_bandwidth(self.bw)

    def get_algo(self):
        return self.algo

    def set_algo(self, algo):
        self.algo = algo
        self._algo_callback(self.algo)
        self.eq.set_algorithm(ieee802_11.Equalizer(self.algo))




def main(top_block_cls=demo_s5_pluto, options=None):

    qapp = Qt.QApplication(sys.argv)

    tb = top_block_cls()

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
