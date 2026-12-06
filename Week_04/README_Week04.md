# Week 4 — From time to frequency: FFT, phase correction and constellations

> **CDIG 2025/26 · SDR Project · IEEE 802.11a/g/p OFDM receiver in GNU Radio**
> Basis: Bloessl *et al.* (SRIF'13), sections 2.5 and 2.6
> Flowgraph: [`demo_s4_equalizer.grc`](demo_s4_equalizer.grc)

This week the signal stops being a sequence of samples and becomes a set of **52 complex symbols, one per subcarrier**. This is where the constellation is seen — and where it becomes clear why the paper's receiver is limited to BPSK/QPSK.

---

## 1. `stream_to_vector`: why 64

`blocks_stream_to_vector(num_items=64)` groups 64 consecutive samples into a single vector *item* (vlen = 64) and **propagates the tags** to the start of the vector. Since `sync_long` has already removed the CP, every 64 samples are exactly one OFDM symbol of $3.2\ \mu s$.

| Without `stream_to_vector` | With `stream_to_vector` |
|---|---|
| the FFT would see a continuous stream and mix symbols | each vector is independent and aligned |
| the tags would fall in the middle of a symbol | the `wifi_start` tag sits at the start of the vector |

The block is therefore the **translator between the "samples" domain and the "symbols" domain**: from here on, one item = one FFT = one OFDM symbol.

## 2. The FFT

`fft_vxx(fft_size=64, forward=True, shift=True, window=rectangular)`.

- **64 points**: the 64 subcarriers of 802.11a; the output is $Y[k]$, $k=-32..31$ (with `shift=True`, DC is in the centre of the vector, index 32).
- **no window** (`rectangular`): in an OFDM system the symbol is already periodic by construction (the CP guarantees this); applying a Hanning window would destroy orthogonality and spread energy between subcarriers. A window would only make sense if the symbol were truncated in the middle.
- mapping: subcarrier $k$ is at index $k+32$ of the vector. Thus the pilots $k\in\{-21,-7,+7,+21\}$ are at indices $\{11,25,39,53\}$ — which is why the equalizer code uses exactly those indices.

$$Y[k]=\sum_{n=0}^{63} y[n]\,e^{-j2\pi kn/64}.$$

---

## 3. `OFDM Equalize Symbols` (block `ieee802_11_frame_equalizer`)

It receives **one vector of 64 complex values per symbol** and returns **48 bytes per symbol** (the "soft" bits already quantised). Internally it does five things:

### 3.1 Channel estimation (from the LTS)

The first two symbols of the window are the two repetitions of the LTS. Since the sequence $L[k]$ is known:

$$\hat{H}[k]=\frac{1}{2}\left(\frac{Y_0[k]}{L[k]}+\frac{Y_1[k]}{L[k]}\right).$$

Here $L[k]$ is the LTS in the **frequency domain** ($\pm1$ on the used subcarriers) — not to be confused with the 64 LTS taps in **time**, which `sync_long` uses in the *matched filter*. The same LTS pair is used to estimate the SNR: $\mathrm{SNR}=10\log_{10}\frac{\sum|Y_0+Y_1|^2}{2\sum|Y_0-Y_1|^2}$ (the 2 discounts the noise counted in both copies); this is the value of the `snr` tag. Equalization is then a simple inversion (*zero forcing*):

$$\hat{X}[k]=\frac{Y[k]}{\hat{H}[k]}.$$

With LS (the default algorithm) this estimate is redone for each frame. The alternatives `LMS`, `COMB` and `STA` trade robustness for adaptivity — the four can be compared with the flowgraph's `algo` selector.

### 3.2 Timing error compensation (SFO)

The receiver's sampling clock is not the transmitter's. A relative error $\varepsilon$ (in ppm) produces, on subcarrier $k$ of symbol $m$, a phase **linear in $k$** that grows symbol by symbol. The code compensates for it by multiplying each bin by

$$Y'[k]=Y[k]\;e^{\,j\,2\pi\,k\,(\varepsilon_0+\varepsilon_r)\,m\,\frac{80}{64}},$$

with $k=i-32$ (that is where the `(i - 32)` in the code comes from), $m$ = `d_current_symbol` and $\varepsilon_0=\Delta f/f_c$ (dimensionless) taken from the `wifi_start` tag. The factor $80/64$ is the number of samples per symbol (CP included) over the FFT size: the drift accumulates at the rate of the *transmitted* symbol, but is measured on the *useful* symbol.

### 3.3 Common phase from the pilots

The four pilot subcarriers carry known BPSK, but with two ingredients: the **polarity** $p_m$ changes from symbol to symbol — `POLARITY[(m-2) % 127]`, the 127-element sequence of the standard — and there is a **fixed sign** per pilot. In bins 11/25/39/53 (= $-21/-7/+7/+21$) the fixed signs are $+1,+1,+1,\mathbf{-1}$: the $+21$ pilot carries $-1$.

The code estimates the common phase with the exact combination

$$\hat{\beta}_m=\arg\Big(p_m\,x_{11}+p_m\,x_{25}+p_m\,x_{39}-p_m\,x_{53}\Big),$$

and corrects the whole symbol with $e^{-j\hat{\beta}_m}$ (all 64 bins, before equalizing). The computation is done on the symbol **already SFO-corrected** (§3.2). For $m<2$ — the two LTS — it uses the preamble variant, $\arg(x_{11}-x_{25}+x_{39}+x_{53})$, because the polarity only starts at SIGNAL.

Without this correction, a residual CFO of 1 kHz rotates the constellation by $\approx1.4^\circ$ per symbol; after 20 symbols it is $\approx29^\circ$ — enough to flip bits in QAM.

*Code detail:* `POLARITY[(m-2) % 127]` is evaluated for all symbols; with $m=0$ and $m=1$ the index is $-2$ and $-1$ (in C++ the remainder of a negative is negative), that is, an out-of-bounds read of the array. It does not affect the output — in those symbols $\beta$ uses the preamble branch and the loop is not yet updated — but it is a detail to fix upstream.

### 3.4 Tracking the sampling drift (residual SFO)

What the loop tracks **is not** the CFO — that is corrected symbol by symbol by $\beta$. It is the remaining **sampling drift**. For each pilot the phase is compared with that of the previous symbol and summed:

$$e_r=\arg\Big(\sum_{j}\overline{x_{j}^{(m-1)}}\,x_j^{(m)}\,s_j\Big)\cdot\frac{f_s}{2\pi f_c\cdot 80},$$

where $s_j$ is the fixed sign of the pilot. The result is filtered by a 1st-order low-pass

$$\varepsilon_r\leftarrow(1-\alpha)\,\varepsilon_r+\alpha\,e_r,\qquad \alpha=0.1,$$

and enters the linear correction of §3.2 ($\varepsilon=\varepsilon_0+\varepsilon_r$). This is why a clock drift appears as a **progressive rotation across the subcarriers**, and not as a common phase: CFO gives the same phase on all bins, SFO gives a ramp.

---

## 4. Why the paper is limited to BPSK and QPSK

The **magnitude** equalization assumes a *sinc* shape for the response of the transmitter filters. The paper states explicitly that this shape depends on the transmitter and that, therefore, the amplitude is not reliable enough for QAM:

> *"the current implementation of our block assumes the magnitude of the carriers to be sinc-shaped... this equalization needs some further improvement, as it currently restricts our receiver to BPSK and QPSK modulations."*

In BPSK/QPSK the information is only in the **phase**, which the pilots correct well; in 16/64-QAM the amplitude also decides the symbol, and a 10–15 % error in the estimate of $|H[k]|$ flips adjacent bits.

### 4.1 What is measured today (2025 build)

The current version already decodes QAM on a flat channel. Measurements (3 s ≈ 30 frames, BPSK/QPSK/QAM with the same `threshold` and `sync_length`):

| MCS | noise 0.10 | noise 0.30 | noise 0.50 |
|---|---|---|---|
| BPSK 1/2 | 27 | 27 | 27 |
| QPSK 1/2 | 27 | 27 | 19 |
| 16-QAM 1/2 | 27 | 7 | **0** |
| 64-QAM 2/3 | 26 | **0** | **0** |

**Reading:** the limitation is no longer "QAM does not work" but **sensitivity**. Each modulation step requires ~4–6 dB more SNR; on a channel with selective fading (multipath), QAM degrades much earlier than BPSK because the per-subcarrier magnitude estimate is the weak link. This is the correct interpretation to write in the report: the paper's limitation is one of **amplitude estimation**, and it still shows up in robustness, not in compatibility.

---

## 5. What to observe in the flowgraph

| Sink | Signal | What is expected |
|---|---|---|
| `const_pre` | 64 post-FFT bins, before the equalizer | **rotated** (CFO) and scaled cloud; DC and guard at zero; pilots at ±1 |
| `const_post` | `symbols` message from the equalizer (48 points) | BPSK: 2 clouds at $\pm1$; QPSK: 4; 16-QAM: 16 (with amplitude spread) |
| `spec` | spectrum of the received signal | 20 MHz *sinc* shape, null carriers at the edges |
| `ltf_mf` | correlation with the LTS | two peaks (Week 3) |

### 5.1 How to read a constellation that "does not close"

| Aspect | Interpretation | Action |
|---|---|---|
| Diffuse circular cloud | dominant noise / badly corrected CFO | raise SNR; see `master` with `cfo_hz` |
| Ring-shaped cloud (right phase, wrong amplitude) | poor magnitude equalization | compare LS vs LMS; reduce modulation order |
| 4 clouds but rotated | common phase not corrected | check pilots and polarity |
| Points on a line (real axis only) | BPSK (expected) | — |
| Spread growing over the frame | residual SFO/CFO | see pilot loop; measure tag in Hz |

---

## 6. Experimental protocol

1. **LS vs LMS vs COMB vs STA** (`algo`): same MCS, same noise; record the constellation spread and the no. of decoded frames.
2. **BPSK → 64-QAM** (`encoding`): with fixed noise (0.10), watch the constellation open up and the number of frames drop.
3. **CFO** (`master`, `cfo_hz` = 0, 50, 100, 200 kHz): observe the rotation in `const_pre` and the correction in `const_post`.
4. **Without equalizer**: disable the `eq` block and add a `qtgui_const_sink_x` of type *complex* connected to `v2s_pre` (`const_post` is `msg_complex` and only accepts messages) — the constellation is rotated and scaled; this is the demonstration that the equalizer is needed.

> Note: `const_post` is fed by the `symbols` **message**, published only for data symbols (SIGNAL is not included). That is why the constellation of the SIGNAL field is not seen — it is decoded internally and observed through the tags (Week 5).

---

## 7. Critical analysis

- The FFT is the point where thermal noise is split across 52 bins: each subcarrier has $1/52$ of the power, which lowers the per-subcarrier SNR by $\approx17$ dB relative to the wideband SNR — and that is why OFDM needs FEC.
- The phase correction is **incremental**: an estimation error in one symbol propagates to the next through the loop. A large $\alpha$ tracks the CFO better but amplifies noise; $\alpha=0.1$ is the implementation's compromise.
- *Zero forcing* equalization amplifies the noise on subcarriers with small $|H[k]|$ (deep fading). An MMSE variant would avoid this, but would require estimating the noise variance — it is not implemented.
- The QAM limitation is one of **channel model**, not hardware: with a flat channel and high SNR, QAM gets through; with multipath, it fails first. The right plot for the report is PDR vs SNR **per MCS**, not a binary conclusion.

---

## 8. Checklist and suggested commits

- [ ] Justify 64 samples/vector, `shift=True` and rectangular window
- [ ] Describe the 5 functions of the equalizer (channel, SFO, phase, residual CFO, subset)
- [ ] Pre- and post-equalizer constellations captured
- [ ] MCS × noise table filled in
- [ ] Explain the QAM limitation citing the paper and the measurements

```
s4: stream_to_vector + FFT 64 + pre/post equalizer constellations
s4: MCS and equalizer algorithm selector
s4: sensitivity measurements per MCS (BPSK->64QAM)
s4: analysis of the amplitude limitation (paper vs current build)
```
