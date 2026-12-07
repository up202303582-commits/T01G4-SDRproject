import csv
import os
import struct
import threading
import time
from collections import deque

import numpy as np
import pmt
from gnuradio import gr
from PyQt5 import Qt

# 802.11a/g rates in units of 500 kbit/s, indexed by the decoder's "encoding"
# (BPSK 1/2, BPSK 3/4, QPSK 1/2, QPSK 3/4, 16QAM 1/2, 16QAM 3/4, 64QAM 2/3, 64QAM 3/4).
RATES_500K = [12, 18, 24, 36, 48, 72, 96, 108]

ENC_NAMES = ["BPSK 1/2 (6 Mbit/s)", "BPSK 3/4 (9 Mbit/s)", "QPSK 1/2 (12 Mbit/s)",
             "QPSK 3/4 (18 Mbit/s)", "16-QAM 1/2 (24 Mbit/s)", "16-QAM 3/4 (36 Mbit/s)",
             "64-QAM 2/3 (48 Mbit/s)", "64-QAM 3/4 (54 Mbit/s)"]
SYM_STRIDE = 1         # keep 1 of every N "symbols" messages (raise it if the CPU struggles)
LIVE_POINTS = 48 * 60  # points kept for the "live" view
FRAME_POINTS = 48 * 400  # points kept while waiting for the end of a frame

WINDOW_S = 10.0        # window for detections/s and decoded/detected
LOG_PERIOD_S = 1.0     # one CSV row per second
CSV_COLUMNS = ["run_start", "t_s", "freq_hz", "eq_algo", "threshold", "nwin",
               "gain_db", "detected", "decoded", "decoded_over_detected",
               "frames_per_s", "snr_db", "cfo_khz"]


def _radiotap(freq, snr=None, encoding=None):
    """Radiotap header for one frame.

    Only fields that are really known are written: channel (frequency and band
    flags, 0x0140 = OFDM 5 GHz, 0x00C0 = OFDM 2 GHz), the data rate when the decoder
    reports it, and the SNR as "dB antenna signal" (dB above the noise floor,
    which is what Wireshark shows as SSI Signal in dB). No fake dBm values.
    """
    mhz = int(round(float(freq) / 1e6))
    chan_flags = 0x0140 if float(freq) >= 4e9 else 0x00C0
    present = (1 << 1) | (1 << 3)            # flags, channel
    body = bytes([0x00])                     # flags
    if encoding is not None and 0 <= int(encoding) < len(RATES_500K):
        present |= 1 << 2                    # rate
        body += bytes([RATES_500K[int(encoding)]])
    else:
        body += b"\x00"                      # padding: the channel field is 2-byte aligned
    body += struct.pack("<HH", mhz, chan_flags)
    if snr is not None:
        present |= 1 << 12                   # dB antenna signal
        body += bytes([max(0, min(255, int(round(snr))))])
    return struct.pack("<BBHI", 0, 0, 8 + len(body), present) + body


CLASS_NAMES = {0: "Management", 1: "Control", 2: "Data", 3: "Extension"}
CLASS_ORDER = ["Management", "Control", "Data", "Extension", "Unknown"]

# IEEE 802.11-2007, Table 7-1 (names exactly as Wireshark shows them).
TYPES = {
    (0, 0): "Association Request",
    (0, 1): "Association Response",
    (0, 2): "Reassociation Request",
    (0, 3): "Reassociation Response",
    (0, 4): "Probe Request",
    (0, 5): "Probe Response",
    (0, 6): "Timing Advertisement",
    (0, 8): "Beacon",
    (0, 9): "ATIM",
    (0, 10): "Disassociation",
    (0, 11): "Authentication",
    (0, 12): "Deauthentication",
    (0, 13): "Action",
    (0, 14): "Action No Ack",
    (1, 2): "Trigger",
    (1, 3): "TWT Ack",
    (1, 4): "Beamforming Report Poll",
    (1, 5): "NDP Announcement",
    (1, 6): "Control Frame Extension",
    (1, 7): "Control Wrapper",
    (1, 8): "Block Ack Request",
    (1, 9): "Block Ack",
    (1, 10): "PS-Poll",
    (1, 11): "RTS",
    (1, 12): "CTS",
    (1, 13): "ACK",
    (1, 14): "CF-End",
    (1, 15): "CF-End + CF-Ack",
    (2, 0): "Data",
    (2, 1): "Data + CF-Ack",
    (2, 2): "Data + CF-Poll",
    (2, 3): "Data + CF-Ack + CF-Poll",
    (2, 4): "Null (no data)",
    (2, 5): "CF-Ack (no data)",
    (2, 6): "CF-Poll (no data)",
    (2, 7): "CF-Ack + CF-Poll (no data)",
    (2, 8): "QoS Data",
    (2, 9): "QoS Data + CF-Ack",
    (2, 10): "QoS Data + CF-Poll",
    (2, 11): "QoS Data + CF-Ack + CF-Poll",
    (2, 12): "QoS Null (no data)",
    (2, 14): "QoS CF-Poll (no data)",
    (2, 15): "QoS CF-Ack + CF-Poll (no data)",
}

BACKGROUND = "#ffffff"
CARD = "#b9c6d2"
INK = "#16222e"
MUTED = "#5b6a78"
GREEN = "#0b7a3e"
RED = "#b3261e"
TRACK = "#e6edf3"
BAR = "#2f6f8f"
BAR2 = "#1d4f6b"
BLUE = "#0b57a4"
AMBER = "#946200"
PURPLE = "#5e2a86"
TEAL = "#0f6b6b"
ROSE = "#9b2c5a"


def _read(msg):
    """Return (metadata, PSDU) of a message coming out of decode."""
    if pmt.is_u8vector(msg):
        return None, bytes(pmt.u8vector_elements(msg))
    meta, val = pmt.car(msg), pmt.cdr(msg)
    return meta, bytes(pmt.u8vector_elements(val)) if pmt.is_u8vector(val) else b""


def _to_float(v):
    """Number inside a PMT, whatever its type.

    gr-ieee802-11 (frame_equalizer) tags "snr" and "frequency offset" as doubles
    but "encoding" and "frame bytes" as uint64, and pmt.to_double() refuses a
    uint64 (it only takes reals and longs), so each type is tried in turn.
    """
    if pmt.is_real(v) or pmt.is_integer(v):
        return float(pmt.to_double(v))
    if pmt.is_uint64(v):
        return float(pmt.to_uint64(v))
    return float(pmt.to_python(v))


def _number(meta, key, default=0.0):
    try:
        v = pmt.dict_ref(meta, pmt.intern(key), pmt.PMT_NIL)
        return default if pmt.is_null(v) else _to_float(v)
    except Exception:
        return default


def _opt(meta, key):
    """Like _number, but None when the metadata does not carry the key."""
    if meta is None:
        return None
    return _number(meta, key, None)


def _ideal(enc):
    """Ideal constellation points (unit average power) for a decoder encoding 0..7."""
    if enc is None or not (0 <= int(enc) < 8):
        return []
    m = int(enc) // 2                       # 0 BPSK, 1 QPSK, 2 16-QAM, 3 64-QAM
    if m == 0:
        return [complex(-1, 0), complex(1, 0)]
    levels = {1: [-1, 1], 2: [-3, -1, 1, 3], 3: [-7, -5, -3, -1, 1, 3, 5, 7]}[m]
    norm = {1: 2.0, 2: 10.0, 3: 42.0}[m] ** 0.5
    return [complex(a, b) / norm for a in levels for b in levels]


# minimum distance between ideal points (unit power) for BPSK, QPSK, 16-QAM, 64-QAM
_DMIN = [2.0, 2.0 ** 0.5, 2.0 / 10.0 ** 0.5, 2.0 / 42.0 ** 0.5]


def _guess_order(pts):
    """Fallback when the decoder gives no 'encoding': the lowest-order
    modulation whose ideal points fit the (unit-power) symbols well.
    Returns an encoding index (0, 2, 4 or 6, i.e. the 1/2-rate one of each
    modulation; only the modulation matters for the drawing) or None."""
    if len(pts) < 48:
        return None
    z = np.asarray(pts[-48 * 40:], dtype=np.complex64)
    power = float(np.mean(np.abs(z) ** 2))
    if power <= 0:
        return None
    z = z / power ** 0.5
    for m in range(4):
        ideal = np.asarray(_ideal(2 * m), dtype=np.complex64)
        err = np.min(np.abs(z[:, None] - ideal[None, :]), axis=1)
        if float(np.sqrt(np.mean(err ** 2))) < 0.25 * _DMIN[m]:
            return 2 * m
    return None


def _mac(data):
    return ":".join("%02x" % b for b in data)


CLASS_COLORS = {"Management": BLUE, "Control": AMBER, "Data": GREEN,
                "Extension": PURPLE}


class _Metric(Qt.QWidget):
    """Card with a big number, its change and a 60 s sparkline."""

    def __init__(self, title, unit, color, decimals=1):
        super().__init__()
        self.title = title
        self.unit = unit
        self.color = Qt.QColor(color)
        self.decimals = decimals
        self.value = None
        self.delta = 0.0
        self.hist = deque(maxlen=120)
        self.setMinimumSize(340, 120)

    def push(self, value):
        if self.value is not None:
            self.delta = value - self.value
        self.value = value
        self.hist.append(value)
        self.update()

    def paintEvent(self, _ev):
        p = Qt.QPainter(self)
        p.setRenderHint(Qt.QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        fill = Qt.QLinearGradient(r.topLeft(), r.bottomLeft())
        fill.setColorAt(0, Qt.QColor(BACKGROUND))
        fill.setColorAt(1, Qt.QColor("#f6f8fb"))
        p.setPen(Qt.Qt.NoPen)
        p.setBrush(Qt.QBrush(fill))
        p.drawRoundedRect(r, 10, 10)
        p.setPen(Qt.QPen(Qt.QColor(CARD), 1))
        p.setBrush(Qt.Qt.NoBrush)
        p.drawRoundedRect(r, 10, 10)
        p.setPen(Qt.Qt.NoPen)
        p.setBrush(self.color)
        p.drawRoundedRect(Qt.QRect(r.left() + 2, r.top() + 10, 4, r.height() - 20), 2, 2)
        font = p.font()
        font.setBold(True)
        font.setPointSize(8)
        font.setLetterSpacing(Qt.QFont.AbsoluteSpacing, 1.2)
        p.setFont(font)
        p.setPen(Qt.QColor(MUTED))
        p.drawText(18, 24, self.title.upper())
        font.setLetterSpacing(Qt.QFont.PercentageSpacing, 100)
        if self.value is None:
            font.setBold(False)
            font.setPointSize(10)
            p.setFont(font)
            p.drawText(18, 58, "waiting for frames...")
            p.end()
            return
        text = (("%%.%df" % self.decimals) % self.value)
        font.setBold(True)
        font.setPointSize(26)
        p.setFont(font)
        p.setPen(Qt.QColor(INK))
        p.drawText(16, 62, text)
        width = p.fontMetrics().width(text)
        font.setBold(False)
        font.setPointSize(10)
        p.setFont(font)
        p.setPen(Qt.QColor(MUTED))
        p.drawText(22 + width, 62, self.unit)
        if abs(self.delta) > 1e-9:
            up = self.delta > 0
            p.setPen(Qt.QColor(GREEN) if up else Qt.QColor(RED))
            font.setBold(True)
            font.setPointSize(11)
            p.setFont(font)
            arrow = (u"▲ +%%.%df" if up else u"▼ %%.%df") % self.decimals
            p.drawText(Qt.QRect(0, 38, r.width() - 16, 24),
                       Qt.Qt.AlignRight | Qt.Qt.AlignVCenter,
                       arrow % (abs(self.delta)))
        values = list(self.hist)
        if len(values) > 1:
            top, bottom = r.top() + 76, r.bottom() - 10
            vmin, vmax = min(values), max(values)
            span = (vmax - vmin) or 1.0
            step = (r.width() - 32) / float(len(values) - 1)
            points = [(18 + i * step,
                       bottom - (v - vmin) / span * (bottom - top))
                      for i, v in enumerate(values)]
            if vmax - vmin < 1e-9:
                middle = (top + bottom) / 2.0
                points = [(x, middle) for x, _y in points]
            path = Qt.QPainterPath(Qt.QPointF(*points[0]))
            for point in points[1:]:
                path.lineTo(Qt.QPointF(*point))
            area = Qt.QPainterPath(path)
            area.lineTo(points[-1][0], bottom)
            area.lineTo(points[0][0], bottom)
            area.closeSubpath()
            shade = Qt.QColor(self.color)
            shade.setAlpha(40)
            p.setPen(Qt.Qt.NoPen)
            p.setBrush(shade)
            p.drawPath(area)
            p.setPen(Qt.QPen(self.color, 2))
            p.setBrush(Qt.Qt.NoBrush)
            p.drawPath(path)
        p.end()


class _Bars(Qt.QWidget):
    """Bars per class (header) and per type, with count and percentage."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.total = 1
        self.peak = 1
        self.setMinimumHeight(300)

    def push(self, by_type, by_class):
        rows = []
        for cls in CLASS_ORDER:
            types = [(n, c) for (n, cl), c in by_type.items() if cl == cls]
            if not types:
                continue
            types.sort(key=lambda t: (-t[1], t[0]))
            rows.append(("class", cls, sum(c for _n, c in types)))
            rows.extend(("type", name, c) for name, c in types)
        self.rows = rows
        self.total = max(1, sum(by_type.values()))
        self.peak = max([c for _t, _n, c in rows] or [1])
        self.update()

    def paintEvent(self, _ev):
        p = Qt.QPainter(self)
        p.setRenderHint(Qt.QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        p.setPen(Qt.Qt.NoPen)
        p.setBrush(Qt.QColor(BACKGROUND))
        p.drawRoundedRect(r, 10, 10)
        p.setPen(Qt.QPen(Qt.QColor(CARD), 1))
        p.setBrush(Qt.Qt.NoBrush)
        p.drawRoundedRect(r, 10, 10)
        font = p.font()
        font.setBold(True)
        font.setPointSize(8)
        font.setLetterSpacing(Qt.QFont.AbsoluteSpacing, 1.2)
        p.setFont(font)
        p.setPen(Qt.QColor(MUTED))
        p.drawText(16, 24, "FRAMES BY CLASS AND TYPE  (COUNT AND PERCENTAGE)")
        font.setLetterSpacing(Qt.QFont.PercentageSpacing, 100)
        if not self.rows:
            font.setBold(False)
            font.setPointSize(10)
            p.setFont(font)
            p.drawText(16, 54, "no frames yet")
            p.end()
            return
        height = max(16.0, (r.height() - 52) / float(len(self.rows)))
        x0, x1 = 16 + 180, r.right() - 150
        max_width = max(40, x1 - x0)
        for fraction in (0.25, 0.5, 0.75):
            x = x0 + max_width * fraction
            p.setPen(Qt.QPen(Qt.QColor("#edf1f5"), 1, Qt.Qt.DotLine))
            p.drawLine(int(x), 36, int(x), r.bottom() - 10)
        for i, (kind, name, n) in enumerate(self.rows):
            y = int(38 + i * height)
            is_class = kind == "class"
            color = Qt.QColor(CLASS_COLORS.get(name, BAR)) if is_class else Qt.QColor(BAR)
            font.setBold(is_class)
            font.setPointSize(10 if is_class else 9)
            p.setFont(font)
            p.setPen(Qt.QColor(INK if is_class else MUTED))
            p.drawText(16 + (0 if is_class else 12), y + 13, name)
            width = max(3, min(max_width,
                               int(max_width * n / float(self.peak or 1))))
            p.setPen(Qt.Qt.NoPen)
            p.setBrush(Qt.QColor(TRACK))
            p.drawRoundedRect(Qt.QRectF(x0, y + 3, max_width, 11), 4, 4)
            if is_class:
                p.setBrush(color)
            else:
                grad = Qt.QLinearGradient(x0, 0, x0 + width, 0)
                grad.setColorAt(0, Qt.QColor(BAR2))
                grad.setColorAt(1, color)
                p.setBrush(Qt.QBrush(grad))
            p.drawRoundedRect(Qt.QRectF(x0, y + 3, width, 11), 4, 4)
            p.setPen(Qt.QColor(INK if is_class else MUTED))
            p.drawText(Qt.QRect(int(x0 + max_width) + 8, y, 140, 18),
                       Qt.Qt.AlignLeft | Qt.Qt.AlignVCenter,
                       "%d  (%.1f%%)" % (n, 100.0 * n / self.total))
        p.end()


class _Constellation(Qt.QWidget):
    """Equalized data symbols (scaled to unit power) with the ideal points on top."""

    SPAN = 1.6

    def __init__(self):
        super().__init__()
        self.pts = []
        self.enc = None
        self.setMinimumSize(300, 320)

    def push(self, pts, enc):
        self.pts = pts
        self.enc = enc
        self.update()

    def paintEvent(self, _ev):
        p = Qt.QPainter(self)
        p.setRenderHint(Qt.QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        p.setPen(Qt.Qt.NoPen)
        p.setBrush(Qt.QColor(BACKGROUND))
        p.drawRoundedRect(r, 10, 10)
        p.setPen(Qt.QPen(Qt.QColor(CARD), 1))
        p.setBrush(Qt.Qt.NoBrush)
        p.drawRoundedRect(r, 10, 10)
        font = p.font()
        font.setBold(True)
        font.setPointSize(8)
        font.setLetterSpacing(Qt.QFont.AbsoluteSpacing, 1.2)
        p.setFont(font)
        p.setPen(Qt.QColor(MUTED))
        p.drawText(16, 24, "CONSTELLATION (EQUALIZED SYMBOLS)")
        font.setLetterSpacing(Qt.QFont.PercentageSpacing, 100)
        font.setBold(False)
        font.setPointSize(9)
        p.setFont(font)
        fm = p.fontMetrics()
        line_h = fm.lineSpacing()
        # room for the two text lines under the plot, measured with the real font
        # (with screen scaling the old fixed 28 px was too small and they overlapped)
        text_h = 2 * line_h + 12
        side = max(60, min(r.width() - 24, r.height() - 40 - text_h - 6))
        half = side / 2.0
        cx = r.left() + r.width() / 2.0
        cy = r.top() + 40 + half

        def sx(v):
            return cx + v / self.SPAN * half

        def sy(v):
            return cy - v / self.SPAN * half

        p.setPen(Qt.QPen(Qt.QColor("#d5dde5"), 1))
        p.drawRect(Qt.QRectF(cx - half, cy - half, side, side))
        p.drawLine(int(cx - half), int(cy), int(cx + half), int(cy))
        p.drawLine(int(cx), int(cy - half), int(cx), int(cy + half))
        p.setPen(Qt.QPen(Qt.QColor("#edf1f5"), 1, Qt.Qt.DotLine))
        for g in (-1.0, 1.0):
            p.drawLine(int(sx(g)), int(cy - half), int(sx(g)), int(cy + half))
            p.drawLine(int(cx - half), int(sy(g)), int(cx + half), int(sy(g)))
        # keep the dots inside the plot so they never cover the text below
        p.setClipRect(Qt.QRectF(cx - half - 4, cy - half - 4, side + 8, side + 8))
        pts = self.pts
        if len(pts) > 3000:
            pts = pts[::len(pts) // 3000 + 1]
        if pts:
            power = sum(abs(z) ** 2 for z in pts) / float(len(pts))
            k = 1.0 / (power ** 0.5) if power > 0 else 1.0
            dot = Qt.QColor(TEAL)
            dot.setAlpha(110)
            p.setPen(Qt.Qt.NoPen)
            p.setBrush(dot)
            for z in pts:
                x, y = z.real * k, z.imag * k
                if abs(x) < self.SPAN * 1.4 and abs(y) < self.SPAN * 1.4:
                    p.drawEllipse(Qt.QPointF(sx(x), sy(y)), 1.6, 1.6)
        enc = self.enc
        if enc is not None and 0 <= int(enc) < 8:
            what = "last decoded frame: " + ENC_NAMES[int(enc)]
        else:
            enc = _guess_order(self.pts)
            if enc is not None:
                what = ("modulation guessed from the points: "
                        + ENC_NAMES[enc].split(" ")[0])
            else:
                what = "no 'encoding' from the decoder, modulation unclear"
        p.setPen(Qt.QPen(Qt.QColor(AMBER), 2))
        p.setBrush(Qt.Qt.NoBrush)
        for z in _ideal(enc):
            p.drawEllipse(Qt.QPointF(sx(z.real), sy(z.imag)), 5, 5)
        p.setClipping(False)
        p.setPen(Qt.QColor(MUTED))
        width = r.width() - 32
        base2 = r.bottom() - 8 - fm.descent()
        base1 = base2 - line_h
        p.drawText(16, base1, fm.elidedText(
            "%d points  |  ideal points in amber" % len(self.pts),
            Qt.Qt.ElideRight, width))
        p.drawText(16, base2, fm.elidedText(what, Qt.Qt.ElideRight, width))
        p.end()


class _Window(Qt.QWidget):
    def __init__(self, blk):
        super().__init__()
        self.blk = blk
        self.setWindowTitle("802.11a/g/p statistics - receiver")
        self.resize(1150, 900)
        self.m_rate = _Metric("Frames per second", "f/s", BLUE, 1)
        self.m_snr = _Metric("SNR", "dB", GREEN, 1)
        self.m_cfo = _Metric("CFO", "kHz", AMBER, 1)
        self.m_thr = _Metric("PSDU throughput", "Mbit/s", PURPLE, 3)
        self.m_det = _Metric("Detections (last %d s)" % WINDOW_S, "det/s", TEAL, 1)
        self.m_ratio = _Metric("Decoded / detected (last %d s)" % WINDOW_S, "%", ROSE, 1)
        grid = Qt.QGridLayout()
        grid.setContentsMargins(8, 8, 8, 4)
        grid.setSpacing(8)
        grid.addWidget(self.m_rate, 0, 0)
        grid.addWidget(self.m_snr, 0, 1)
        grid.addWidget(self.m_cfo, 1, 0)
        grid.addWidget(self.m_thr, 1, 1)
        grid.addWidget(self.m_det, 2, 0)
        grid.addWidget(self.m_ratio, 2, 1)
        self.summary_label = Qt.QLabel("")
        self.summary_label.setWordWrap(True)
        self.summary_label.setStyleSheet("color:%s; font-size:10px;" % INK)
        self.bars = _Bars()
        self.const = _Constellation()
        self.chk_frame = Qt.QCheckBox("last decoded frame only (off = last ~60 symbols, any frame)")
        self.chk_frame.setChecked(True)
        self.footer = Qt.QLabel("")
        self.footer.setWordWrap(True)
        self.footer.setStyleSheet("color:%s; font-size:10px;" % MUTED)
        self.footer.setTextInteractionFlags(Qt.Qt.TextSelectableByMouse)
        lay = Qt.QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.addLayout(grid)
        lay.addWidget(self.summary_label)
        mid = Qt.QHBoxLayout()
        mid.addWidget(self.bars, 3)
        right = Qt.QVBoxLayout()
        right.addWidget(self.chk_frame)
        right.addWidget(self.const, 1)
        mid.addLayout(right, 2)
        lay.addLayout(mid, 1)
        lay.addWidget(self.footer)

    def place_beside(self):
        """Put this window next to the main one instead of on top of it."""
        try:
            screen = Qt.QApplication.primaryScreen().availableGeometry()
            others = [w for w in Qt.QApplication.topLevelWidgets()
                      if w is not self and w.isVisible() and w.width() > 200]
            if others:
                main = max(others, key=lambda w: w.width() * w.height())
                x = main.frameGeometry().right() + 8
            else:
                x = screen.right()
            if x + self.width() > screen.right():
                # no room to the right of the main window: stick to the screen edge
                x = max(screen.left(), screen.right() - self.width())
            self.move(x, screen.top() + 30)
        except Exception:
            pass

    def refresh(self):
        r = self.blk.summary()
        self.m_rate.push(r["rate"])
        self.m_snr.push(r["snr"])
        self.m_cfo.push(r["cfo"] / 1000.0)
        self.m_thr.push(r["throughput"])
        self.m_det.push(r["det_rate"])
        self.m_ratio.push(r["ratio_win"])
        self.bars.push(r["by_type"], r["by_class"])
        self.const.push(r["pts_frame"] if self.chk_frame.isChecked() else r["pts_live"],
                        r["enc"])
        total = max(1, r["frames"])
        parts = [
            "%s %.1f%%" % (cls, 100.0 * r["by_class"].get(cls, 0) / total)
            for cls in CLASS_ORDER
            if r["by_class"].get(cls)
        ]
        top = ", ".join("%s (%d)" % (m, n) for m, n in r["top"])
        self.summary_label.setText(
            " | ".join(parts)
            + "   |   detected %d, decoded %d (%.1f%%)"
            % (r["detected"], r["frames"], r["ratio_total"])
            + "   |   SNR min-max: %.1f - %.1f dB   |   CFO: %.1f kHz"
            % (r["snr_min"], r["snr_max"], r["cfo"] / 1000.0)
            + ("   |   busiest: " + top if top else "")
        )
        p = r["params"]
        self.footer.setText(
            "last: %s (%s) - %s -> %s - %d B   |   %d frames, %d B - %.1f s\n"
            "params: freq %.0f MHz, threshold %.2f, N_win %d, gain %.0f dB, EQ %d\n"
            "filter: wlan.fc.type_subtype == %s\n"
            "pcap: %s   |   csv: %s"
            % (r["last_name"], r["last_class"], r["last_ta"], r["last_ra"],
               r["last_len"], r["frames"], r["bytes"], r["duration"],
               p["freq"] / 1e6, p["threshold"], p["nwin"], p["gain_db"], p["eq_algo"],
               r["last_hex"], r["pcap_file"], r["csv_file"])
        )


class blk(gr.sync_block):
    """802.11 decoded-frame statistics, pcap writer and CSV logger.

    Stream input 0: output of sync_short (only used to count "wifi_start" tags,
    i.e. detections). Message input "in": decoded frames from decode_mac.
    Message input "symbols": equalized data symbols from frame_equalizer
    (a vector of complex values per OFDM symbol), drawn as a constellation.
    freq, threshold, nwin, gain_db and eq_algo describe the current receiver
    settings; they are only recorded (CSV, window, radiotap), not applied here.
    """

    def __init__(self, freq=5.18e9, threshold=0.75, nwin=48, gain_db=40.0,
                 eq_algo=0):
        gr.sync_block.__init__(self, name="pcap + statistics",
                               in_sig=[np.complex64], out_sig=None)
        self._p = {"freq": float(freq), "threshold": float(threshold),
                   "nwin": int(nwin), "gain_db": float(gain_db),
                   "eq_algo": int(eq_algo)}
        self.message_port_register_in(pmt.intern("in"))
        self.set_msg_handler(pmt.intern("in"), self.handle)
        self.message_port_register_in(pmt.intern("symbols"))
        self.set_msg_handler(pmt.intern("symbols"), self.handle_symbols)
        self._live = deque(maxlen=LIVE_POINTS)    # last symbols, any frame
        self._cur = deque(maxlen=FRAME_POINTS)    # symbols since the last decoded frame
        self._frame_pts = []                      # symbols of the last decoded frame
        self._frame_enc = None
        self._sym_n = 0
        self._sym_warned = False
        self._lock = threading.Lock()
        self._stop_evt = threading.Event()
        self._frames = 0
        self._bytes = 0
        self._detected = 0
        self._snr = deque(maxlen=64)
        self._cfo = deque(maxlen=64)
        self._by_type = {}
        self._by_addr = {}
        self._hist = deque()
        self._snaps = deque()          # (t, detected, decoded) once per second
        self._latest = ("-", "", "0x00", "-", "-", 0)
        self._t_start = time.time()
        self._reset_interval(self._t_start)
        base = os.getcwd()
        try:
            base = os.path.dirname(os.path.abspath(__file__))
        except NameError:
            pass
        self.pcap_path = os.path.join(base, "cdig_80211a.pcap")
        self._f = open(self.pcap_path, "wb", buffering=0)
        self._f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 127))
        print("pcap:", self.pcap_path, flush=True)
        self.csv_path = os.path.join(base, "cdig_results.csv")
        self._run_start = time.strftime("%Y-%m-%d %H:%M:%S",
                                        time.localtime(self._t_start))
        self._csv = None
        try:
            new = (not os.path.exists(self.csv_path)
                   or os.path.getsize(self.csv_path) == 0)
            self._csv = open(self.csv_path, "a", newline="", encoding="utf-8")
            self._csv_w = csv.writer(self._csv)
            if new:
                self._csv_w.writerow(CSV_COLUMNS)
                self._csv.flush()
            print("csv:", self.csv_path, flush=True)
        except Exception as exc:
            print("csv disabled:", exc, flush=True)
            self._csv = None
        self._logger = threading.Thread(target=self._log_loop, daemon=True)
        self._logger.start()
        self._window = None
        try:
            app = Qt.QApplication.instance()
            if app is not None and not os.environ.get("STATS_NO_WINDOW"):
                self._window = _Window(self)
                self._window.show()
                Qt.QTimer.singleShot(600, self._window.place_beside)
                self._timer = Qt.QTimer()
                self._timer.timeout.connect(self._window.refresh)
                self._timer.start(500)
        except Exception:
            self._window = None

    # ----- receiver settings (recorded, and used to label CSV rows) -----------

    def _change(self, name, value):
        if self._p.get(name) == value:
            return
        # close the current interval with the old settings, then switch
        self._roll_interval(write=True)
        self._p[name] = value

    def set_freq(self, v):
        self._change("freq", float(v))

    def set_threshold(self, v):
        self._change("threshold", float(v))

    def set_nwin(self, v):
        self._change("nwin", int(v))

    def set_gain_db(self, v):
        self._change("gain_db", float(v))

    def set_eq_algo(self, v):
        self._change("eq_algo", int(v))

    freq = property(lambda s: s._p["freq"], set_freq)
    threshold = property(lambda s: s._p["threshold"], set_threshold)
    nwin = property(lambda s: s._p["nwin"], set_nwin)
    gain_db = property(lambda s: s._p["gain_db"], set_gain_db)
    eq_algo = property(lambda s: s._p["eq_algo"], set_eq_algo)

    # ----- detections (stream input) -------------------------------------------

    def work(self, input_items, output_items):
        n = len(input_items[0])
        tags = self.get_tags_in_window(0, 0, n, pmt.intern("wifi_start"))
        if tags:
            with self._lock:
                self._detected += len(tags)
                self._det_i += len(tags)
        return n

    # ----- equalized symbols (message input) ------------------------------------

    def handle_symbols(self, msg):
        self._sym_n += 1
        if self._sym_n % SYM_STRIDE:
            return
        try:
            v = pmt.cdr(msg) if pmt.is_pair(msg) else msg
            pts = list(pmt.c32vector_elements(v))
        except Exception:
            if not self._sym_warned:
                self._sym_warned = True
                print("symbols: unexpected message type, constellation off", flush=True)
            return
        with self._lock:
            self._live.extend(pts)
            self._cur.extend(pts)

    # ----- decoded frames (message input) --------------------------------------

    def handle(self, msg):
        meta, data = _read(msg)
        if not data:
            return
        kind = ((data[0] >> 2) & 0x3, (data[0] >> 4) & 0xF)
        code = "0x%02X" % data[0]
        name = TYPES.get(kind, "Other (%s)" % code)
        cls = CLASS_NAMES.get(kind[0], "Unknown")
        snr = _number(meta, "snr") if meta is not None else 0.0
        cfo = _number(meta, "frequency offset") if meta is not None else 0.0
        ta = _mac(data[10:16]) if len(data) >= 16 else "-"
        ra = _mac(data[4:10]) if len(data) >= 10 else "-"
        t = time.time()
        rec = _radiotap(self._p["freq"], _opt(meta, "snr"), _opt(meta, "encoding")) + data
        self._f.write(struct.pack("<IIII", int(t), int((t % 1) * 1e6),
                                  len(rec), len(rec)) + rec)
        enc = _opt(meta, "encoding")
        with self._lock:
            # the symbols collected since the previous decoded frame belong to this one
            self._frame_pts = list(self._cur)
            self._cur.clear()
            self._frame_enc = enc
            self._frames += 1
            self._bytes += len(data)
            self._snr.append(snr)
            self._cfo.append(cfo)
            self._dec_i += 1
            if meta is not None:
                self._snr_sum_i += snr
                self._snr_n_i += 1
                self._cfo_i = cfo
            key = (name, cls)
            self._by_type[key] = self._by_type.get(key, 0) + 1
            if ta != "-":
                self._by_addr[ta] = self._by_addr.get(ta, 0) + 1
            self._latest = (name, cls, code, ta, ra, len(data))
            self._hist.append((t, self._frames))
            while len(self._hist) > 1 and self._hist[0][0] < t - 2.0:
                self._hist.popleft()

    # ----- CSV log -------------------------------------------------------------

    def _reset_interval(self, now):
        self._i_t0 = now
        self._det_i = 0
        self._dec_i = 0
        self._snr_sum_i = 0.0
        self._snr_n_i = 0
        self._cfo_i = None

    def _roll_interval(self, write):
        """Write the CSV row of the interval that is closing and start a new one."""
        with self._lock:
            now = time.time()
            dt = now - self._i_t0
            if write and self._csv is not None and dt >= 0.5:
                p = self._p
                det, dec = self._det_i, self._dec_i
                try:
                    self._csv_w.writerow([
                        self._run_start,
                        "%.1f" % (now - self._t_start),
                        "%.0f" % p["freq"], p["eq_algo"],
                        "%.3f" % p["threshold"], p["nwin"], "%.1f" % p["gain_db"],
                        det, dec,
                        ("%.4f" % (dec / float(det))) if det else "",
                        "%.3f" % (dec / dt),
                        ("%.2f" % (self._snr_sum_i / self._snr_n_i)) if self._snr_n_i else "",
                        ("%.2f" % (self._cfo_i / 1000.0)) if self._cfo_i is not None else "",
                    ])
                    self._csv.flush()
                except Exception:
                    pass
            self._reset_interval(now)

    def _log_loop(self):
        while not self._stop_evt.wait(LOG_PERIOD_S):
            self._roll_interval(write=True)
            with self._lock:
                now = time.time()
                self._snaps.append((now, self._detected, self._frames))
                while len(self._snaps) > 1 and self._snaps[0][0] < now - WINDOW_S:
                    self._snaps.popleft()

    # ----- summary for the window ----------------------------------------------

    def summary(self):
        with self._lock:
            n = self._frames
            now = time.time()
            t0, n0 = self._hist[0] if self._hist else (now, n)
            ws_t, ws_det, ws_dec = (self._snaps[0] if self._snaps
                                    else (self._t_start, 0, 0))
            det_win = self._detected - ws_det
            dec_win = n - ws_dec
            snr = list(self._snr)
            cfo = list(self._cfo)
            by_class = {c: sum(v for (_n, cl), v in self._by_type.items() if cl == c)
                        for c in CLASS_ORDER}
            latest = self._latest
            return {
                "frames": n,
                "bytes": self._bytes,
                "detected": self._detected,
                "det_rate": det_win / max(1e-6, now - ws_t),
                "ratio_win": min(100.0, 100.0 * dec_win / det_win) if det_win > 0 else 0.0,
                "ratio_total": (min(100.0, 100.0 * n / self._detected)
                                if self._detected else 0.0),
                "rate": (n - n0) / max(1e-6, now - t0),
                "throughput": self._bytes * 8.0 / 1e6 / max(1e-6, now - self._t_start),
                "duration": now - self._t_start,
                "snr": snr[-1] if snr else 0.0,
                "snr_min": min(snr) if snr else 0.0,
                "snr_max": max(snr) if snr else 0.0,
                "cfo": cfo[-1] if cfo else 0.0,
                "by_type": dict(self._by_type),
                "by_class": by_class,
                "top": sorted(self._by_addr.items(), key=lambda kv: (-kv[1], kv[0]))[:3],
                "last_name": latest[0],
                "last_class": latest[1],
                "last_hex": latest[2],
                "last_ta": latest[3],
                "last_ra": latest[4],
                "last_len": latest[5],
                "pcap_file": self.pcap_path,
                "csv_file": self.csv_path if self._csv is not None else "(off)",
                "params": dict(self._p),
                "pts_live": list(self._live),
                "pts_frame": list(self._frame_pts),
                "enc": self._frame_enc,
            }

    def stop(self):
        self._stop_evt.set()
        try:
            self._roll_interval(write=True)
        except Exception:
            pass
        for f in (self._f, self._csv):
            try:
                if f is not None:
                    f.close()
            except Exception:
                pass
        try:
            if self._window is not None:
                self._window.close()
        except Exception:
            pass
        return True
