# Week 1 — 802.11a/g frame detection: autocorrelation, power and $N_{win}$

> **CDIG 2025/26 · SDR Project · IEEE 802.11a/g/p OFDM receiver in GNU Radio**
> Basis: Bloessl *et al.*, *An IEEE 802.11a/g/p OFDM Receiver for GNU Radio* (SRIF'13), section 2.2
> Flowgraph: [`demo_s1_autocorrelacao.grc`](demo_s1_autocorrelacao.grc)

The goal of the week is to **understand how the start of a frame is detected before any synchronisation exists**: using only an algebraic property of the preamble (the 16-sample periodicity of the *Short Training Sequence*) and a normalisation by the power. By the end we should be able to reproduce Figure 2 of the paper and explain, with numbers, the effect of $N_{win}$.

---

## 1. 802.11a system parameters (reference table)

| Parameter | Value | Derivation |
|---|---|---|
| Channel bandwidth | 20 MHz | standard (smaller useful occupancy, see below) |
| Subcarrier spacing | $\Delta f = 312.5$ kHz | $20\,\text{MHz}/64$ |
| FFT / IFFT size | $N_{FFT}=64$ | 64 subcarriers |
| Sampling rate | $f_s = 20$ Msps | $N_{FFT}\cdot\Delta f$ |
| Duration of one FFT symbol | $T_{FFT}=3.2\ \mu s$ | $1/\Delta f = 64/f_s$ |
| Cyclic prefix (GI) | $T_{GI}=0.8\ \mu s = 16$ samples | 20 % of $T_{FFT}$ |
| OFDM symbol duration | $T_{sym}=4.0\ \mu s = 80$ samples | $64+16$ |
| Used subcarriers | 52 | 48 data + 4 pilots |
| Null subcarriers | 12 | 1 DC + 11 guard |
| Pilots | $k=\{-21,-7,+7,+21\}$ | known BPSK, variable polarity |
| STS pattern | 16 samples, repeated 10× | 160 samples = $8\ \mu s$ |
| LTS pattern | 64 samples, repeated 2× (+GI2 of 32) | 160 samples = $8\ \mu s$ |
| Full preamble | 320 samples | $16\ \mu s$ |
| Data rates | 6 to 54 Mbit/s | 8 MCS schemes |

### 1.1 Why there are unused subcarriers and where they are

- **DC ($k=0$)**: the local oscillator and the ADC produce a DC *offset*; a subcarrier exactly at baseband would carry that error, not information.
- **Guard: $k\in[-32,-27]$ (6) and $k\in[+27,+31]$ (5)**: the transmitter spectral mask requires the energy to fall off before the edge of the 20 MHz channel; the outer subcarriers would be attenuated by the analogue filter and would create adjacent-channel interference. They act as a transition band.
- Useful consequence: only $52/64 = 81.25\%$ of the bins carry energy → $52\times312.5\ \text{kHz} = 16.25$ MHz occupied.

### 1.2 Why the STS is detectable without knowing the sequence

The STS is a 16-sample pattern repeated 10 times. This means

$$s[n+16] \approx s[n] \quad \text{for } 0 \le n < 144,$$

that is, **periodicity with lag 16** (0.8 µs, 1.25 MHz). A receiver can test this property without knowing *which* pattern it is — this is the essential difference compared with the *matched filter*, which requires the known sequence.

---

## 2. The Schmidl & Cox detector (section 2.2 of the paper)

### 2.1 The three equations

With $s[n]$ the received complex sample and $N_{win}$ the integration window:

$$a[n]=\sum_{k=0}^{N_{win}-1} s[n+k]\,s^{*}[n+k+16] \tag{1}$$

$$p[n]=\sum_{k=0}^{N_{win}-1}\left|s[n+k]\right|^{2} \tag{2 (as printed in the paper)}$$

$$c[n]=\frac{\left|a[n]\right|}{p[n]} \tag{3}$$

The product $s[n+k]\,s^{*}[n+k+16]$ has phase $\approx 0$ when the two samples are equal (STS) and random phase otherwise. The sum over $N_{win}$ samples is therefore a **moving average that acts as a low-pass filter**: it reduces the noise and turns the periodicity into a plateau (large $|a|$) lasting $\approx 160$ samples.

The normalisation by $p[n]$ makes $c[n]$ **scale invariant**: if the receiver gain doubles, $a$ and $p$ double and $c$ does not change. That is why the detector works with different gains — the gain only matters insofar as it changes the SNR (see §5.4).

### 2.2 The detail that decides the *threshold*: the power window

The reference implementation (`gr-ieee802-11`) computes the power over **$N_{win}+16$** samples, not $N_{win}$:

$$p_{impl}[n]=\sum_{k=0}^{N_{win}+15}\left|s[n+k]\right|^{2}.$$

This choice covers the union of the two windows of (1) and prevents the normalisation from "seeing" less energy than the correlation. The side effect is a **theoretical ceiling**:

$$\left|a[n]\right| \le \sqrt{A\,B} \le \frac{A+B}{2} \le p_{impl}[n]
\;\Longrightarrow\;
c[n] \le \frac{N_{win}}{N_{win}+16}.$$

For $N_{win}=48$: $c_{max}=48/64=\mathbf{0.75}$. **A threshold of 0.8 never fires** — which is exactly what is measured (see §6). If we build the chain with $p$ over $N_{win}$ (as in equation 2 of the paper and in the original `wifi_detect.grc`), $c\to1$ and the value 0.8 becomes reasonable. **The threshold is not an absolute number: it is relative to the normalisation used.**

> ⚠️ Practical caution: changing the power window also changes the **group delay** of the moving average ($(N-1)/2$ samples). The chain becomes misaligned and the receiver stops decoding even if the detector fires. In our flowgraphs $N_{win}+16$ is kept to match the reference.

### 2.3 Expected noise level in $c[n]$

For i.i.d. complex Gaussian noise ($|a|$ is the sum of $N_{win}$ uncorrelated products), and neglecting the delay between the windows:

$$\mathbb{E}\big[|a|\big]\approx\sqrt{N_{win}}\,\sigma^{2},\qquad
p \approx (N_{win}+16)\,\sigma^{2}
\;\Longrightarrow\;
c_{\text{noise}}\approx\frac{\sqrt{N_{win}}}{N_{win}+16}.$$

For $N_{win}=48$: $c_{\text{noise}}\approx 6.93/64 \approx \mathbf{0.11}$. The signal plateau is at 0.75 and the noise at 0.11 — hence the comfortable margin for a threshold between 0.4 and 0.6. The fluctuations of $c$ in noise grow as $1/\sqrt{N_{win}}$, which explains the need for `min_plateau`.

---

## 3. Flowgraph map

`demo_s1_autocorrelacao.grc` is **self-contained**: it includes a complete 802.11a transmitter (MAC → *mapper* → subcarrier allocator → IFFT → CP), an AWGN channel and the detection chain. It needs no hardware or external files.

| Block (name in GRC) | Type | Function |
|---|---|---|
| `msg_strobe` → `mac_tx` → `mapper` | `blocks_message_strobe`, `ieee802_11_mac`, `ieee802_11_mapper` | generates MPDUs and encodes the PHY (BPSK 1/2 by default) |
| `pad` → `gain_block` → `channel` | `foo_packet_pad2`, `blocks_multiply_const_xx`, `channels_channel_model` | silence between frames, RX gain, AWGN |
| `d16` → `conj` → `mult` | `blocks_delay`, `blocks_conjugate_cc`, `blocks_multiply_xx` | $s[n]\,s^{*}[n-16]$ — **the autocorrelation product** |
| `ma_c` | `blocks_moving_average_xx` (complex) | **eq. (1)**: moving average of $N_{win}$ |
| `mag_c` | `blocks_complex_to_mag` | $|a[n]|$ |
| `mag2` → `ma_p` | `blocks_complex_to_mag_squared`, `blocks_moving_average_xx` (float) | **eq. (2)**: power over $N_{win}+16$ |
| `div` | `blocks_divide_xx` (float) | **eq. (3)**: $c[n]=|a|/p$ |
| `sink_c`, `sink_p` | `qtgui_time_sink_x` | Figure 2: $c[n]$ and $p[n]$ |

The paper splits the computation into eight standard blocks precisely so that VOLK can be used for each operation — there is no "magic": (1)–(3) are sums, products and a division.

**Execution note — the `pad` buffer.** `foo_packet_pad2` is a *tagged stream* block: `general_work` only calls `work()` when the output buffer has room for `ninput + pad_front + pad_tail` items, and the default buffer (~1365 items) is not enough. The symptom is treacherous — GRC starts, but the thread aborts with `Buffer too small for min_noutput_items` and the flow **stops, with no visible error in the interface**. Every `.grc` in this repository has `minoutbuf = 65536` in the `pad` block (512 KB at 20 Msps), which solves the problem.

---

## 4. Answers to the lab guide

**Where are the tags mentioned in section 2.1?**
The paper uses *stream tags* to annotate the start of the frame (`wifi_start`), the frame duration/encoding and the symbol index. In this week's chain there are no tags yet: `sync_short` (Week 2) is the first block that introduces them. In this flowgraph the signal exists but is not yet used to "open the valve".

**Which blocks compute the autocorrelation?**
`d16` (delay of 16), `conj`, `mult` (complex product) and `ma_c` (sliding sum). Equivalently: $a[n]=\sum_{k} s[n+k]s^*[n+k+16]$.

**Which compute the power?**
`mag2` ($|s|^2$) and `ma_p` (moving average over $N_{win}+16$). Note: if we use $N_{win}$ instead of $N_{win}+16$, we get equation (2) exactly as printed in the paper.

**How to obtain a plot like Figure 2?**
1. Run the flowgraph with `noise = 0.02` and `N_win = 48`.
2. In `sink_c`, use trigger `Auto`, level 0.5, window of 1024 samples (51 µs).
3. Observe: baseline $\approx0.1$ (noise), wide plateau $\approx0.75$ for 160 samples (8 µs), abrupt drop at the end of the STS.
4. Overlay `sink_p`: $p[n]$ rises ~24 samples **before** the plateau of $c$ (the power average starts rising as soon as energy comes in) and falls afterwards — the time signature of a causal average.

**Effect of varying $N_{win}$**
See §5 and the table in §6. Summary: increasing $N_{win}$ reduces the noise variance (more stable plateau) but **widens the transitions** and **delays detection** by $\approx N_{win}/2$ samples; above $N_{win}+16>160$ the window already includes LTS samples and the plateau is no longer flat.

---

## 5. Experimental protocol

### 5.1 Experiment A — shape of $c[n]$
- `N_win = 48`, `noise = 0.02`, `gain = 1.0`.
- Record (screenshot + values read with the cursor): $c_{\text{noise}}$, $c_{\text{plateau}}$, plateau width in samples, rise instant relative to the start of the frame.

### 5.2 Experiment B — sweep of $N_{win}$
For $N_{win}\in\{16,32,48,64,80,112,128\}$ (change the slider and **restart**; the taps are computed at construction):

| $N_{win}$ | theoretical $c_{max}$ $=N/(N+16)$ | measured $c_{max}$ (simulation) | Useful plateau width | Observation |
|---|---|---|---|---|
| 16 | 0.50 | **0.497** | narrow, noisy | at the limit of threshold 0.56 |
| 32 | 0.667 | **0.668** | good | |
| 48 | 0.750 | **0.755** | good | value from the paper |
| 64 | 0.800 | — | — | $N+16=80$: already touches the 2nd symbol |
| 80 | 0.833 | — | — | window > useful STS (144) |
| 128 | 0.889 | — | — | no longer sees a "periodic STS" |

*(The measured values were obtained with the simulation model described in §6.1; fill in the remaining cells with your own measurements.)*

### 5.3 Experiment C — noise sensitivity
Sweep `noise` from 0.01 to 0.30 and record when $c_{\text{plateau}}$ drops below 0.5 and when false plateaus appear in the noise.

### 5.4 Experiment D — gain
Sweep `gain` from 1.0 to 0.002 **with fixed noise**. Since $c$ is normalised, the plateau stays — but the SNR falls and the fluctuations grow. This shows that **the detector is invariant to gain, but not to SNR**: in practice, lowering the LNA gain worsens the noise figure and the plateau degrades.

---

## 6. Expected results and critical analysis

### 6.1 Measurements of $c[n]$ (this week's flowgraph)

Included simulation (802.11a TX + AWGN), GNU Radio 3.10.12 + `gr-ieee802-11`, 20 Msps, BPSK 1/2, 10 B payload, 1 frame/100 ms, noise 0.05. Values obtained from the same chain running headless (0.8 s of signal):

| $N_{win}$ | theoretical $c_{max}$ | measured $c_{max}$ | median (noise/silence floor) | p99 |
|---|---|---|---|---|
| 16 | 0.500 | **0.497** | 0.050 | 0.260 |
| 32 | 0.667 | **0.668** | 0.069 | 0.503 |
| 48 | 0.750 | **0.755** | 0.082 | 0.749 |

The agreement between theory and measurement is the most direct validation of the normalisation model of §2.2: the maximum is **not** 1, it is $N_{win}/(N_{win}+16)$.

**Consequence for the *threshold*:** since the noise floor is at 0.05–0.10 and the plateau at 0.75, a threshold between 0.4 and 0.6 separates the two regimes with margin. The full *threshold* sweep (with the decoding chain) is in [Week 2](../Semana_02/README_Semana02.md#22-measured-effect-of-varying-the-threshold): 0.40–0.75 decode, 0.78–0.80 fail.

**Conclusion:** the detector is a **threshold on a normalised ratio**, not on an amplitude. The value 0.8 in the lab guide assumes $p$ over $N_{win}$; with the implementation's normalisation ($N_{win}+16$) the maximum is 0.75 — anyone who does not know this wrongly concludes that "the detector does not work".

### 6.2 What is seen in the plots (and why)

- **$c[n]$**: rectangular plateau of ~160 samples. The rise is not instantaneous: it starts when the 48-sample window is completely inside the STS and saturates after $\approx N_{win}$ samples. The fall is symmetric.
- **$p[n]$**: "step" with a 64-sample ramp ($N_{win}+16$), delayed by $\approx (N_{win}+15)/2$ samples relative to the signal. During the silence between frames, $p\to$ noise and $c$ can become **undefined** if $p=0$ (division by zero). See §7.
- **Effect of $N_{win}$**: the plateau *value* grows with $N_{win}$ (ceiling $N/(N+16)$) and the noise variance falls, but the transitions widen and the threshold crossing is delayed by $\approx N_{win}/2$ samples. The trade-off is between **decision stability** (clean plateau) and **time resolution** (knowing exactly where the frame starts). For `sync_short`, what matters is the crossing instant — and `sync_long` inherits that error of a few samples (Week 3, §5.2).

---

## 7. Limitations and *problem solving*

| Symptom | Cause | Diagnosis | Mitigation |
|---|---|---|---|
| $c[n]$ = `nan`/`inf` in silence | $p=0$ → division 0/0 | look at `sink_p` in the interval between frames | guarantee minimum noise, use `blocks.divide_xx` with a guard (e.g. `max(p, eps)`) or `blocks.null_sink`+`valve` |
| Plateau at 0.75 but threshold 0.8 does not fire | ceiling $N/(N+16)$ | compute $48/64$ | lower the threshold to 0.5–0.6 **or** normalise by $N_{win}$ |
| No detection with a strong signal | `gain` too low (signal before the noise) | check `sink_p` | raise `gain` |
| False plateaus in noise | low threshold + `min_plateau` = 1 | count tags/s | raise threshold or `min_plateau` |
| "Tilted" plateau | large CFO | see §Week 3 | the magnitude $|a|$ is immune to CFO; the phase is not (used later) |

**Teaching failure case (carries over to Week 2):** this demo has no detector — `threshold` only comes into play in `demo_s2_sync_short`. There, with `threshold = 0.80`, $c[n]$ still shows the plateau at 0.75 and `Tag Debug` stays **empty**. It is the clearest example that the parameter must be interpreted together with the normalisation.

---

## 8. Checklist and suggested commits

- [ ] All 802.11a parameters derived (not memorised) — §1
- [ ] Flowgraph runs and shows $c[n]$ and $p[n]$ — `demo_s1_autocorrelacao.grc`
- [ ] $N_{win}$ table filled in with our own measurements
- [ ] Explanation of the $N/(N+16)$ ceiling with the 0.75/0.80 measurement
- [ ] Explicit identification of the blocks of (1) and (2)

Suggested commits (incremental history, "process/progress" criterion):

```
s1: Schmidl & Cox chain with c[n] and p[n] probes
s1: self-contained simulated 802.11a Tx/Rx (no Pluto)
s1: c_max vs Nwin measurements and analysis of the N/(N+16) ceiling
s1: note on division by zero in silence
```
