import threading
import time
from collections import deque

import numpy as np
import pmt
from gnuradio import gr


class blk(gr.decim_block):
    """Estatisticas RX numa janela deslizante de janela_s segundos.

    Saidas (float): 0 detetadas (tags com a chave tag_key na entrada),
    1 descodificadas (mensagem 'decoded', FCS ok), 2 PDR (%), 3 tramas/s.
    """

    def __init__(self, janela_s=10.0, decim=20000, tag_key='wifi_start'):
        gr.decim_block.__init__(
            self, name='RX stats',
            in_sig=[np.complex64],
            out_sig=[np.float32] * 4,
            decim=int(decim))
        self.janela_s = max(0.1, float(janela_s))
        self._dec = max(1, int(decim))
        self._det = deque()
        self._ok = deque()
        self._lock = threading.Lock()
        self._key = pmt.intern(str(tag_key).strip() or 'wifi_start')
        self._t0 = time.monotonic()
        self.message_port_register_in(pmt.intern('decoded'))
        self.set_msg_handler(pmt.intern('decoded'), self._on_decoded)

    def _on_decoded(self, msg):
        with self._lock:
            self._ok.append(time.monotonic())

    def work(self, input_items, output_items):
        n_out = len(output_items[0])
        n_in = n_out * self._dec
        tags = self.get_tags_in_window(0, 0, n_in, self._key)
        now = time.monotonic()
        with self._lock:
            if tags:
                self._det.extend([now] * len(tags))
            lim = now - self.janela_s
            while self._det and self._det[0] < lim:
                self._det.popleft()
            while self._ok and self._ok[0] < lim:
                self._ok.popleft()
            det = len(self._det)
            ok = len(self._ok)
            # a janela so conta por inteiro depois de decorrido janela_s
            decorrido = max(1e-3, min(self.janela_s, now - self._t0))
        # uma trama nao pode ser descodificada sem ter sido detetada antes;
        # acima de 100% e so desalinhamento das duas janelas
        pdr = min(100.0, 100.0 * ok / det) if det else 0.0
        for k, v in enumerate((float(det), float(ok), pdr, ok / decorrido)):
            output_items[k][:] = v
        return n_out
