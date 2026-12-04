import os
import struct
import threading
import time
from collections import deque

import pmt
from gnuradio import gr
from PyQt5 import Qt

RADIOTAP = (
    struct.pack("<BBHI", 0, 0, 17, 0x86E)
    + bytes([0x00, 0x0C])
    + struct.pack("<HH", 178, 0)
    + bytes([10, 0, 1])
)

TIPOS = {
    (0, 4): "Probe Req", (0, 5): "Probe Resp", (0, 8): "Beacon",
    (0, 12): "Action", (1, 9): "Block Ack", (1, 11): "RTS",
    (1, 12): "CTS", (1, 13): "ACK", (2, 0): "Data", (2, 4): "Null",
    (2, 12): "QoS Null",
}
ORDEM = ["Beacon", "Probe Req", "Probe Resp", "Action", "RTS", "CTS", "ACK",
         "Block Ack", "Data", "Null", "QoS Null", "Outro"]

FUNDO = "#ffffff"
CARTAO = "#b9c6d2"
TINTA = "#16222e"
SUAVE = "#5b6a78"
VERDE = "#0b7a3e"
VERMELHO = "#b3261e"
TRILHO = "#e6edf3"
BARRA = "#2f6f8f"
AZUL = "#0b57a4"
AMBAR = "#946200"
ROXO = "#5e2a86"


def _pcap_path():
    try:
        base = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        base = os.getcwd()
    return os.path.join(base, "cdig_80211a.pcap")


def _ler(msg):
    """Devolve (metadados, PSDU) de uma mensagem do decode."""
    meta, val = msg, None
    if pmt.is_pair(msg) or pmt.is_tuple(msg):
        meta, val = pmt.car(msg), pmt.cdr(msg)
    if val is not None and pmt.is_u8vector(val):
        return meta, bytes(pmt.u8vector_elements(val))
    if pmt.is_u8vector(msg):
        return None, bytes(pmt.u8vector_elements(msg))
    return None, b""


def _num(meta, chave, omissao=0.0):
    try:
        v = pmt.dict_ref(meta, pmt.intern(chave), pmt.PMT_NIL)
        if pmt.is_null(v):
            return omissao
        return float(pmt.to_double(v))
    except Exception:
        return omissao


class _Metrica(Qt.QWidget):
    """Numero grande escuro + seta de subida/descida + linha de 60 s."""

    def __init__(self, titulo, unidade, cor, casas=1):
        super().__init__()
        self.titulo = titulo
        self.unidade = unidade
        self.cor = Qt.QColor(cor)
        self.casas = casas
        self.hist = deque()
        self.valor = None
        self.delta = 0.0
        self.setMinimumSize(340, 160)

    def novo(self, valor, t):
        if self.valor is not None:
            self.delta = valor - self.valor
        self.valor = valor
        self.hist.append((t, valor))
        while self.hist and self.hist[0][0] < t - 60.0:
            self.hist.popleft()
        self.update()

    def paintEvent(self, _ev):
        p = Qt.QPainter(self)
        p.setRenderHint(Qt.QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        p.fillRect(r, Qt.QColor(FUNDO))
        p.setPen(Qt.QPen(Qt.QColor(CARTAO), 1))
        p.drawRoundedRect(r, 6, 6)
        fonte = p.font()
        fonte.setBold(True)
        fonte.setPointSize(8)
        fonte.setLetterSpacing(Qt.QFont.AbsoluteSpacing, 1.2)
        p.setFont(fonte)
        p.setPen(Qt.QColor(SUAVE))
        p.drawText(12, 20, self.titulo.upper())
        fonte.setLetterSpacing(Qt.QFont.PercentageSpacing, 100)
        if self.valor is None:
            fonte.setBold(False)
            fonte.setPointSize(10)
            p.setFont(fonte)
            p.drawText(12, 50, "a espera de tramas...")
            p.end()
            return
        fonte.setBold(True)
        fonte.setPointSize(30)
        p.setFont(fonte)
        p.setPen(Qt.QColor(TINTA))
        txt = ("%%.%df" % self.casas) % self.valor
        p.drawText(10, 60, txt)
        largura = p.fontMetrics().width(txt)
        fonte.setBold(False)
        fonte.setPointSize(11)
        p.setFont(fonte)
        p.setPen(Qt.QColor(SUAVE))
        p.drawText(16 + largura, 60, self.unidade)
        if abs(self.delta) > 1e-9:
            sobe = self.delta > 0
            p.setPen(Qt.QColor(VERDE) if sobe else Qt.QColor(VERMELHO))
            fonte.setBold(True)
            fonte.setPointSize(13)
            p.setFont(fonte)
            dtxt = ("\u25b2 +%.2f" if sobe else "\u25bc %.2f") % abs(self.delta)
            p.drawText(Qt.QRect(0, 36, r.width() - 14, 30),
                       Qt.Qt.AlignRight | Qt.Qt.AlignVCenter, dtxt)
        if len(self.hist) > 1:
            x0, x1 = self.hist[0][0], self.hist[-1][0]
            vals = [v for _t, v in self.hist]
            lo, hi = min(vals), max(vals)
            if hi - lo < 1e-9:
                lo, hi = lo - 1.0, hi + 1.0
            topo, fundo, esq, dir_ = 86, r.height() - 26, 12, r.width() - 12
            p.setPen(Qt.QPen(Qt.QColor(CARTAO), 1, Qt.Qt.DotLine))
            p.drawLine(esq, fundo, dir_, fundo)
            pts = []
            for t, v in self.hist:
                x = esq + (dir_ - esq) * ((t - x0) / max(1e-6, x1 - x0))
                y = fundo - (fundo - topo) * ((v - lo) / (hi - lo))
                pts.append(Qt.QPointF(x, y))
            p.setPen(Qt.QPen(self.cor, 2.2))
            p.drawPolyline(Qt.QPolygonF(pts))
            fonte.setBold(False)
            fonte.setPointSize(8)
            p.setFont(fonte)
            p.setPen(Qt.QColor(SUAVE))
            vmin = ("min %%.%df" % self.casas) % lo
            vmax = ("max %%.%df" % self.casas) % hi
            p.drawText(esq, fundo + 14, vmin)
            p.drawText(Qt.QRect(0, fundo + 4, r.width() - 12, 14),
                       Qt.Qt.AlignRight, vmax)
        p.end()


class _Barras(Qt.QWidget):
    """Barras horizontais por tipo de trama, com contagem e percentagem."""

    def __init__(self, ordem):
        super().__init__()
        self.ordem = ordem
        self.contagens = {}
        self.setMinimumHeight(360)

    def novo(self, por_tipo):
        self.contagens = {n: por_tipo.get(n, (0, 0))[0] for n in self.ordem}
        self.update()

    def paintEvent(self, _ev):
        p = Qt.QPainter(self)
        p.setRenderHint(Qt.QPainter.Antialiasing)
        r = self.rect().adjusted(1, 1, -1, -1)
        p.fillRect(r, Qt.QColor(FUNDO))
        p.setPen(Qt.QPen(Qt.QColor(CARTAO), 1))
        p.drawRoundedRect(r, 6, 6)
        fonte = p.font()
        fonte.setBold(True)
        fonte.setPointSize(8)
        fonte.setLetterSpacing(Qt.QFont.AbsoluteSpacing, 1.2)
        p.setFont(fonte)
        p.setPen(Qt.QColor(SUAVE))
        p.drawText(12, 20, "TRAMAS POR TIPO (TOTAL E PERCENTAGEM)")
        total = max(1, sum(self.contagens.values()))
        maximo = max(1, max(self.contagens.values() or [1]))
        usados = [n for n in self.ordem if self.contagens.get(n, 0) > 0]
        if not usados:
            fonte.setBold(False)
            fonte.setPointSize(10)
            p.setFont(fonte)
            p.drawText(12, 50, "ainda sem tramas")
            p.end()
            return
        base = 36
        altura = (r.height() - base - 10) / len(usados)
        rotulo = 132
        xbarra = 12 + rotulo + 8
        largura_max = max(40, r.width() - xbarra - 150)
        for i, nome in enumerate(usados):
            n = self.contagens.get(nome, 0)
            y = int(base + i * altura)
            fonte.setBold(True)
            fonte.setPointSize(10)
            p.setFont(fonte)
            p.setPen(Qt.QColor(TINTA))
            p.drawText(12, y + 14, nome)
            largura = max(4, int(largura_max * (n / float(maximo))))
            p.setPen(Qt.Qt.NoPen)
            p.setBrush(Qt.QColor(TRILHO))
            p.drawRect(Qt.QRect(xbarra, y + 4, largura_max, 12))
            p.setBrush(Qt.QColor(BARRA))
            p.drawRect(Qt.QRect(xbarra, y + 4, largura, 12))
            p.setPen(Qt.QColor(TINTA))
            p.drawText(Qt.QRect(xbarra + largura_max + 8, y, 140, 18),
                       Qt.Qt.AlignLeft | Qt.Qt.AlignVCenter,
                       "%d  (%.1f%%)" % (n, 100.0 * n / total))
        p.end()


class _Janela(Qt.QWidget):
    def __init__(self, blk):
        super().__init__()
        self.blk = blk
        self.setWindowTitle("Estatisticas 802.11a/g/p - recetor")
        self.resize(1000, 860)
        self.m_taxa = _Metrica("Tramas por segundo", "t/s", AZUL, 1)
        self.m_snr = _Metrica("SNR", "dB", VERDE, 1)
        self.m_cfo = _Metrica("CFO", "kHz", AMBAR, 1)
        self.m_deb = _Metrica("Debito PSDU", "Mbit/s", ROXO, 3)
        grade = Qt.QGridLayout()
        grade.setContentsMargins(8, 8, 8, 4)
        grade.setSpacing(8)
        grade.addWidget(self.m_taxa, 0, 0)
        grade.addWidget(self.m_snr, 0, 1)
        grade.addWidget(self.m_cfo, 1, 0)
        grade.addWidget(self.m_deb, 1, 1)
        self.resumo = Qt.QLabel("")
        self.resumo.setStyleSheet("color:%s; font-size:10px;" % TINTA)
        self.barras = _Barras(ORDEM)
        self.baixo = Qt.QLabel("")
        self.baixo.setWordWrap(True)
        self.baixo.setStyleSheet("color:%s; font-size:10px;" % SUAVE)
        self.baixo.setTextInteractionFlags(Qt.Qt.TextSelectableByMouse)
        lay = Qt.QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.addLayout(grade)
        lay.addWidget(self.resumo)
        lay.addWidget(self.barras, 1)
        lay.addWidget(self.baixo)

    def actualiza(self):
        r = self.blk.resumo()
        t = time.time()
        self.m_taxa.novo(r["taxa"], t)
        self.m_snr.novo(r["snr"], t)
        self.m_cfo.novo(r["cfo"] / 1000.0, t)
        self.m_deb.novo(r["debito"], t)
        self.barras.novo(r["por_tipo"])
        self.resumo.setText(
            "SNR min-max: %.1f - %.1f dB   |   CFO: %.1f kHz   |   SNR agora: %.1f dB"
            % (r["snr_min"], r["snr_max"], r["cfo"] / 1000.0, r["snr"]))
        self.baixo.setText(
            "ultima: %s   %s -> %s   (%d B)   |   %d tramas, %d B\n%s"
            % (r["ultimo_tipo"], r["ultimo_ta"], r["ultimo_ra"],
               r["ultimo_len"], r["tramas"], r["bytes"], r["ficheiro"]))


class blk(gr.sync_block):
    def __init__(self):
        gr.sync_block.__init__(self, name="pcap + estatisticas",
                               in_sig=None, out_sig=None)
        self.message_port_register_in(pmt.intern("in"))
        self.set_msg_handler(pmt.intern("in"), self.handle)
        self._lock = threading.Lock()
        self._tramas = 0
        self._bytes = 0
        self._snr = deque(maxlen=64)
        self._cfo = deque(maxlen=64)
        self._por_tipo = {}
        self._hist = deque()
        self._ultimo = ("-", "", "", 0)
        self._t_inicio = time.time()
        self.ficheiro = _pcap_path()
        self._f = open(self.ficheiro, "wb", buffering=0)
        self._f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 127))
        print("pcap:", self.ficheiro, flush=True)
        self._janela = None
        try:
            app = Qt.QApplication.instance()
            if app is not None and not os.environ.get("ESTAT_SEM_JANELA"):
                self._janela = _Janela(self)
                self._janela.show()
                self._relogio = Qt.QTimer()
                self._relogio.timeout.connect(self._janela.actualiza)
                self._relogio.start(500)
        except Exception:
            self._janela = None

    def handle(self, msg):
        meta, dados = _ler(msg)
        if not dados:
            return
        tipo = ((dados[0] >> 2) & 0x3, (dados[0] >> 4) & 0xF)
        nome = TIPOS.get(tipo, "Outro")
        snr = _num(meta, "snr") if meta is not None else 0.0
        cfo = _num(meta, "frequency offset") if meta is not None else 0.0
        ta = ":".join("%02x" % b for b in dados[10:16]) if len(dados) >= 16 else ""
        ra = ":".join("%02x" % b for b in dados[4:10]) if len(dados) >= 10 else ""
        t = time.time()
        rec = RADIOTAP + dados
        self._f.write(struct.pack("<IIII", int(t), int((t % 1) * 1e6),
                                  len(rec), len(rec)) + rec)
        with self._lock:
            self._tramas += 1
            self._bytes += len(dados)
            self._snr.append(snr)
            self._cfo.append(cfo)
            cont, _ult = self._por_tipo.get(nome, (0, 0))
            self._por_tipo[nome] = (cont + 1, len(dados))
            self._ultimo = (nome, ta, ra, len(dados))
            self._hist.append((t, self._tramas))
            while len(self._hist) > 1 and self._hist[0][0] < t - 2.0:
                self._hist.popleft()

    def resumo(self):
        with self._lock:
            n = self._tramas
            agora = time.time()
            t0, n0 = self._hist[0] if self._hist else (agora, n)
            taxa = (n - n0) / max(1e-6, agora - t0)
            snr = list(self._snr)
            cfo = list(self._cfo)
            return {
                "tramas": n,
                "bytes": self._bytes,
                "taxa": taxa,
                "debito": self._bytes * 8.0 / 1e6 / max(1e-6, agora - self._t_inicio),
                "snr": snr[-1] if snr else 0.0,
                "snr_min": min(snr) if snr else 0.0,
                "snr_max": max(snr) if snr else 0.0,
                "cfo": cfo[-1] if cfo else 0.0,
                "por_tipo": dict(self._por_tipo),
                "ultimo_tipo": self._ultimo[0],
                "ultimo_ta": self._ultimo[1],
                "ultimo_ra": self._ultimo[2],
                "ultimo_len": self._ultimo[3],
                "ficheiro": self.ficheiro,
            }

    def stop(self):
        try:
            self._f.close()
        except Exception:
            pass
        return True
