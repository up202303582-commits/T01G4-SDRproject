# Week 3 — OFDM Sync Long: *matched filter*, CFO and the delay of the input branch

> **CDIG 2025/26 · SDR Project · IEEE 802.11a/g/p OFDM receiver in GNU Radio**
> Basis: Bloessl *et al.* (SRIF'13), sections 2.3 and 2.4
> Flowgraph: [`demo_s3_sync_long.grc`](demo_s3_sync_long.grc)

After the valve opens, the stream is still not usable: the samples are **rotated by a frequency offset** and it is not known where each OFDM symbol starts. `OFDM Sync Long` solves both with a single operation — correlating the received window with the known *Long Training Sequence*.

---

## 1. Why the frequency must be corrected

TX and RX oscillators have manufacturing errors and thermal drifts. A relative error $\varepsilon$ (in ppm) translates into a CFO

$$\Delta f = \varepsilon\cdot f_c .$$

At 5 GHz, $\pm20$ ppm → $\pm100$ kHz at each end; two independent devices can be 200 kHz apart. In samples, this is an accumulated phase rotation

$$\varphi[n] = 2\pi\frac{\Delta f}{f_s}\,n .$$

Consequences, in order of severity:

1. **Loss of orthogonality (ICI)**: within a 3.2 µs symbol, a CFO of 100 kHz accumulates $2\pi\cdot10^5\cdot3.2\times10^{-6}=2.01$ rad — the subcarriers are no longer orthogonal and interference between them appears.
2. **Common phase error per symbol**: even after correcting the bulk, a residual of 1 kHz rotates the constellation by $\approx1.4^\circ$ per symbol ($2\pi\Delta fT_{sym}$); after 20 symbols it is $\approx29^\circ$ — incompatible with QAM.
3. **Timing error** (SFO): the sampling clock also has ppm; the effect is a phase **linear in the subcarrier index**, which grows symbol by symbol.

That is why the receiver estimates the CFO at **two scales**: a coarse estimate on the STS (robust, low precision) and a fine one on the LTS (precise), and then tracks the residual with the pilots (Week 4).

---

## 2. Coarse estimate on the STS

During the STS, $s[n]\approx s[n+16]$. With CFO and noise,

$$a=\sum_{n=0}^{N_{short}-17}s[n]\,s^{*}[n+16]\approx e^{j\omega 16}\sum|s[n]|^{2},$$

because all products share the same 16-sample rotation. Hence

$$\hat{\omega}=\frac{1}{16}\arg\{a\},\qquad
\hat{\Delta f}=\frac{\hat{\omega}}{2\pi}f_s
=\frac{f_s}{2\pi\cdot16}\arg\{a\}. \tag{4}$$

Notes on rigour:

- the **argument of the sum** is used, not the mean of the arguments: small-amplitude samples (more affected by noise) are automatically down-weighted — this is the reason given in the paper;
- the unambiguous range is $|\Delta f|<f_s/(2\cdot16)=625$ kHz;
- the estimate is applied sample by sample in `sync_short`:
  $$s'[m]=s[m]\,e^{-j\hat{\omega}m}. \tag{5}$$

## 3. Fine estimate on the LTS

The LTS repeats the same 64-sample pattern twice. Let $c_1,c_2$ be the two *matched filter* peaks separated by $D=64$. Then

$$\hat{\omega}_{fine}=\frac{1}{64}\arg\{c_1 c_2^{*}\},\qquad
\hat{\Delta f}_{fine}=\frac{\hat{\omega}_{fine}}{2\pi}f_s,$$

with range $|\Delta f|<f_s/(2\cdot64)=156.25$ kHz. It is about 4× more precise than the STS estimate (the comparison baseline is 4× larger), but has a 4× smaller range — hence the mandatory order: **first coarse, then fine**.

### 3.1 What the implementation does, line by line

`sync_long` (source `maint-3.10`):

1. **Matched filter** with the 64 LTS coefficients (`d_fir`, taps `LONG`), applied to the first `SYNC_LENGTH` samples of the window.
2. **`search_frame_start()`**: sorts the correlations by magnitude, looks at the 4 largest and searches for a pair whose indices are **64** apart — when it finds one, it returns immediately; 63 and 65 are accepted as a *fallback*, but the estimate may be replaced by a later combination. If found:
   - $\text{d\_frame\_start}=\min(\text{indices})$;
   - $\hat{\omega}_{fine}=\arg(c_i c_k^*)/\Delta$, with $\Delta$ the spacing found.
   If not found, $\text{d\_frame\_start}=\text{SYNC\_LENGTH}$ (worst case — see §6).
3. **Copy and correction**: outputs `in_delayed` corrected by $e^{j n\hat{\omega}_{fine}}$, keeping the **128 samples** of the two LTS and, from then on, removing the CP:

$$s\leftarrow\big(\underbrace{s[n_P+16],\dots,s[n_P+79]}_{\text{symbol }0},\;
\underbrace{s[n_P+96],\dots}_{\text{symbol }1}\big). \tag{8}$$

4. **Tag**: at the instant the alignment is confirmed, it inserts `wifi_start` with value
   $$\Delta\omega_{res}=\hat{\omega}_{short}-\hat{\omega}_{long}\quad[\text{rad/sample}].$$
   The equalizer converts it to Hz with $\Delta f=\Delta\omega\cdot f_s/(2\pi)$ and uses it to compensate for the sampling drift.

### 3.2 Why there is a delayed input

`sync_long` cannot align until it has seen `SYNC_LENGTH` samples. When the search ends, those samples **have already been consumed**. The delayed branch (`blocks_delay`) keeps them and the block copies from the delayed branch, not from the main input — it is the simplest way to "go back" in a stream where you cannot rewind.

Design consequence:

$$\boxed{D_{delay} = \text{SYNC\_LENGTH}}$$

If $D$ is smaller, the copy starts **inside** the frame (the start of the LTS is lost); if it is larger, it starts before (noise samples). In both cases the equalizer estimates the channel with an "LTS" that is not the LTS.

---

## 4. Symbol alignment (section 2.4)

With the peaks found, the first data symbol starts at

$$n_P=\max(N_P)+64, \tag{7}$$

because the last *matched filter* peak is 64 samples before the end of the LTS. The "+64" **is not arbitrary**: the peak occurs when the 64-coefficient window is completely over the pattern; the end of the pattern is the start of the first data symbol (the SIGNAL).

The block then delivers 64 samples per symbol (the 16-sample CP is discarded), which explains the direct connection to `blocks_stream_to_vector(num_items=64)`.

### 4.1 Why a *matched filter* here and autocorrelation in detection

| | Detection (STS) | Alignment (LTS) |
|---|---|---|
| Operation | $s[n]s^*[n-16]$, 1 complex multiplication/sample | $\sum_{k=0}^{63} s[n+k]\,LT[k]$, 64 multiplications/sample |
| Samples processed | **all** (continuous 20 Msps) | only $\le$ 540 symbols per frame |
| Precision | enough to "open the window" | sample-level precision |
| Known sequence? | not needed | yes (fixed LTS) |

The paper is explicit: the *matched filter* would be more robust for detection, but would cost 64× more CPU at the point where the stream is continuous. It is used only where the stream has already been reduced.

### 4.2 Figure 3

The diagnostic branch `ltf_mf` (FIR with the same 64 coefficients) + `sink_ltf` reproduces Figure 3: **two narrow, dominant peaks**, 64 samples (3.2 µs) apart, with amplitude $\approx\sum|LT[k]|^2$. Outside them, the correlation with the LTS is low (the STS does not correlate with the LTS). It is this huge separation that allows alignment with 1-sample precision.

---

## 5. Experimental protocol

| Experiment | Variable | What to measure |
|---|---|---|
| A | `sync_length` ∈ {128…480} with `delay` = `sync_length` | no. of decoded frames; position of the 1st peak |
| B | `delay` ∈ {0…480} with `sync_length` = 320 | no. of frames (shows the dependence $D=SL$) |
| C (master) | `cfo_hz` ∈ {−300…+300} kHz | value of the `wifi_start` tag in Hz; constellation rotation before the equalizer |
| D | `threshold` (fixed at 0.56) with large CFO | whether coarse detection still hits the window |

### 5.1 Measured results

Conditions: simulation, 20 Msps, BPSK 1/2, 10 B, 1 frame/100 ms, 4 s, noise 0.01, $\theta=0.56$.

**Sweep of `sync_length` (with `delay` = `sync_length`):**

| `sync_length` | Decoded frames | Reading |
|---|---|---|
| 200 | 0 | window does not contain the two peaks → default alignment |
| 216 | 0 | same |
| **224** | **36** | **measured minimum** (2.8 symbols) |
| 240 | 36 | block default value |
| 320 | 36 | value in the official examples (4 symbols) |
| 480 | 36 | extra margin, latency cost |

**Sweep of `delay` (with `sync_length` = 320):**

| `delay` | Frames | Reading |
|---|---|---|
| 0 | 0 | copy starts 320 samples before the frame |
| 160 | 0 | — |
| 240 | 0 | starts 80 samples before |
| 300 | 0 | 20 samples before: already fails |
| **320** | **35** | correct |
| 340 | 20 | 20 samples after: degrades (incomplete LTS) |
| 400 | 0 | 80 samples after |

**Quantitative conclusion:** the tolerable error is a few samples ($\pm20$ degrades, $\pm80$ breaks). This shows that:
- `delay` is not a "tuning" parameter: it is a **constant of the block**, equal to `SYNC_LENGTH`;
- `sync_length = 240` works, but **only with `delay = 240`**. The pair (240, 240) is valid; the pair (320, 240) — which appears in many lab flowgraphs — is not.

### 5.2 Why 224 is the minimum

The search looks for two peaks 64 samples apart within the `SYNC_LENGTH` window. The first peak occurs $\approx$ 33 samples after the `sync_short` *trigger* (group delay of the 48-sample moving average + the minimum plateau), and the second 64 later. Hence

$$SL_{min} \approx 33+64+64+(\text{margin}) \approx 224.$$

Below that, `search_frame_start` finds no pair and uses $d_{frame\_start}=SYNC\_LENGTH$, shifting the extraction — the equalizer receives samples that are not LTS and the channel estimate is noise.

---

## 6. Critical analysis: what to expect and why

- **Small CFO (< 10 kHz):** the constellation *before* the equalizer rotates slowly over the frame; the `wifi_start` tag has a value close to 0 rad/sample.
- **Large CFO (100 kHz):** the rotation is $\approx144^\circ$ per symbol ($2\pi\Delta f T_{sym}$). The equalizer pilots (Week 4) correct it, but the decision margin degrades; above $\approx300$ kHz the coarse estimate starts to fail due to ambiguity.
- **Large `sync_length`:** more latency and more CPU, but robust to variations in the detector's group delay. 320 is the compromise of the official examples.
- **Wrong `delay`:** catastrophic failure that is easy to diagnose — the post-FFT constellation becomes a "cloud" and the tags exist (detection worked), but nothing decodes. It is a good *debug* exercise: separating "does not detect" (Week 2) from "detects but does not align" (Week 3).

---

## 7. *Problem solving*

| Symptom | Probable cause | Check | Fix |
|---|---|---|---|
| Tags exist, constellation is noise | `delay` ≠ `sync_length` | compare the two values | make them equal |
| No `sync_long` tag | `sync_length` < 224 (20 MHz) | reduce to 160 and see it get worse | use 320 |
| LTF peaks missing in `sink_ltf` | very weak signal or huge CFO | look at `sink_c` | raise gain / reduce CFO |
| Constellation rotates over the frame | large residual CFO | tag value in Hz | see Week 4 (pilots) |
| Works at 10 MHz and fails at 20 MHz | doubled time constants | recompute 160/320 | scale `sync_length` with $f_s$ |

**Note on 802.11p (10 MHz):** all lengths double in duration and halve in samples. The preamble becomes 160 samples; `sync_length = 240` still works, but the "correct" value is 160 and `delay` must follow it. Never copy constants between the two configurations.

---

## 8. Checklist and suggested commits

- [ ] Equations (4), (5), (7) and (8) explained with the corresponding code
- [ ] Justification of the "+64" and of the removed CP
- [ ] `sync_length` table and `delay` table with measurements
- [ ] Figure 3 reproduced (`sink_ltf`)
- [ ] Explanation of the `wifi_start` tag in rad/sample and in Hz

```
s3: sync_long + delayed branch (delay=sync_length) in the flow
s3: matched filter probe with the 64 LTS taps (Fig. 3)
s3: SL 200-480 and delay 240-400 measurements; minimum SL=224
s3: CFO injected in master and tag read in Hz
```
