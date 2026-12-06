"""
Week 5 phase probe (independent re-implementation of the pilot phase estimate).

Input : FFT output (64 subcarriers per vector, wifi_start tag on the first LTS).
Output 0: 48 data subcarriers divided by the LTS channel estimate H, WITHOUT phase correction.
Output 1: the same, AFTER removing the common pilot phase beta (what the frame equalizer does).
Frames whose two LTS copies do not match (coherence < min_coh, i.e. false triggers on
noise or other Wi-Fi traffic over the air) are skipped: no output, no PHASEPROBE line.
Console: one line per frame:
  PHASEPROBE frame=<n> nsym=<N> drift=<rad> flip=<fraction> beta=<b0,b1,...> slope=<s0,s1,...>
  beta  = common phase of the 4 pilots (rad), one value per symbol (SIGNAL, DATA 1, DATA 2 ...)
  slope = linear phase across the pilots after removing beta (rad per subcarrier)
  drift = total change of beta over the frame (unwrapped, last minus first symbol), rad
  flip  = fraction of data subcarriers (DATA symbols, BPSK) whose sign WITHOUT phase
          correction differs from the sign WITH correction, i.e. symbols that would be
          decided wrongly if the phase were not corrected
"""
import numpy as np
import pmt
from gnuradio import gr

LTS = [1, 1, -1, -1, 1, 1, -1, 1, -1, 1, 1, 1, 1, 1, 1, -1, -1, 1, 1, -1, 1, -1, 1, 1, 1, 1, 0,
       1, -1, -1, 1, 1, -1, 1, -1, 1, -1, -1, -1, -1, -1, 1, 1, -1, -1, 1, -1, 1, -1, 1, 1, 1, 1]


def polarity_sequence():
    # 802.11a pilot polarity p0..p126: scrambler x^7+x^4+1, all-ones start, 1 -> -1, 0 -> +1
    s = [1] * 7
    out = []
    for _ in range(127):
        b = s[6] ^ s[3]
        out.append(-1.0 if b else 1.0)
        s = [b] + s[:6]
    return np.array(out)


class blk(gr.basic_block):
    """Outputs ONLY the SIGNAL and DATA symbols of each frame (nothing between frames),
    so the constellation sinks show real symbols instead of zeros."""
    def __init__(self, nsym=14, min_coh=0.7):
        gr.basic_block.__init__(self, name="Phase probe (Week 5)",
                                in_sig=[(np.complex64, 64)],
                                out_sig=[(np.complex64, 48), (np.complex64, 48)])
        self.set_tag_propagation_policy(gr.TPP_DONT)
        self.nsym = nsym
        self.min_coh = min_coh   # over the air: skip "frames" whose two LTS copies do not match
        self.good = True
        self.pol = polarity_sequence()
        self.lts = np.zeros(64)
        for i, k in enumerate(range(-26, 27)):
            self.lts[k + 32] = LTS[i]
        self.used = self.lts != 0
        self.pil_bins = [11, 25, 39, 53]                      # k = -21, -7, +7, +21
        self.pil_k = np.array([-21.0, -7.0, 7.0, 21.0])
        self.pil_val = np.array([1.0, 1.0, 1.0, -1.0])       # pilot values before polarity
        self.data_bins = [k + 32 for k in range(-26, 27) if k not in (0, -21, -7, 7, 21)]
        self.n = -1
        self.frame = 0
        self.y0 = None
        self.H = None
        self.betas = []
        self.slopes = []
        self.nflip = 0
        self.ntot = 0

    def _flush(self):
        if self.betas:
            ub = np.unwrap(np.array(self.betas))
            flip = self.nflip / self.ntot if self.ntot else 0.0
            print("PHASEPROBE frame=%d nsym=%d drift=%.4f flip=%.4f beta=%s slope=%s" % (
                self.frame, len(self.betas) - 1, ub[-1] - ub[0], flip,
                ",".join("%.4f" % b for b in self.betas),
                ",".join("%.5f" % s for s in self.slopes)), flush=True)
        self.betas, self.slopes = [], []
        self.nflip = 0
        self.ntot = 0

    def forecast(self, noutput_items, ninputs):
        return [1] * ninputs

    def _one(self, y):
        """Process one input vector. Returns (raw, corrected) for SIGNAL/DATA symbols, else None."""
        res = None
        y = y.astype(np.complex128)
        if self.n == 0:
            self.y0 = y.copy()
        elif self.n == 1:
            H = np.ones(64, dtype=np.complex128)
            H[self.used] = (self.y0[self.used] + y[self.used]) / 2.0 / self.lts[self.used]
            H[np.abs(H) < 1e-9] = 1.0
            self.H = H
            a, b = self.y0[self.used], y[self.used]
            coh = np.abs(np.sum(a * np.conj(b))) / (np.sqrt(np.sum(np.abs(a) ** 2) * np.sum(np.abs(b) ** 2)) + 1e-12)
            self.good = coh >= self.min_coh                      # a real frame repeats its LTS exactly
            if not self.good:
                self.nskip = getattr(self, "nskip", 0) + 1
        elif self.n - 2 <= self.nsym and not self.good:      # false trigger: show nothing
            pass
        elif self.n - 2 <= self.nsym:                         # SIGNAL + data symbols
            z = y / self.H
            p = self.pol[(self.n - 2) % 127]
            pil = z[self.pil_bins] * self.pil_val * p
            beta = float(np.angle(pil.sum()))
            ph = np.angle(pil * np.exp(-1j * beta))
            slope = float(np.sum(self.pil_k * ph) / np.sum(self.pil_k ** 2))
            self.betas.append(beta)
            self.slopes.append(slope)
            raw = z[self.data_bins]
            cor = (z * np.exp(-1j * beta))[self.data_bins]
            if self.n >= 3:                                   # DATA symbols only
                self.nflip += int(np.sum(np.sign(raw.real) != np.sign(cor.real)))
                self.ntot += len(raw)
            res = (raw, cor)
        else:
            self._flush()
        self.n += 1
        return res

    def general_work(self, input_items, output_items):
        x = input_items[0]
        o0, o1 = output_items
        nin = len(x)
        nout_max = min(len(o0), len(o1))
        base = self.nitems_read(0)
        starts = {t.offset - base for t in
                  self.get_tags_in_window(0, 0, nin, pmt.intern("wifi_start"))}
        produced = 0
        i = 0
        while i < nin and produced < nout_max:
            if i in starts:
                self._flush()
                self.frame += 1
                self.n = 0
            if self.n < 0 or self.n - 2 > self.nsym + 1:      # outside a frame: skip
                if self.n >= 0:
                    self.n += 1
                i += 1
                continue
            r = self._one(x[i])
            if r is not None:
                o0[produced][:] = r[0]
                o1[produced][:] = r[1]
                produced += 1
            i += 1
        self.consume(0, i)
        return produced
