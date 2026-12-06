# Week 2 — OFDM Sync Short: the valve, the *thresholds* and the failure modes

> **CDIG 2025/26 · SDR Project · IEEE 802.11a/g/p OFDM receiver in GNU Radio**
> Basis: Bloessl *et al.* (SRIF'13), section 2.2 and the limitations at the end of that section
> Flowgraph: [`demo_s2_sync_short.grc`](demo_s2_sync_short.grc)

Week 1 produced a number $c[n]$ that is $\approx0.75$ during the short preamble and $\approx0.1$ elsewhere. Week 2 uses that number to **decide** and, above all, to **open and close a window** in the stream: `OFDM Sync Short` is not a passive detector, it is a valve that decides which samples go on to the rest of the receiver.

---

## 1. What the block does (state machine)

`ieee802_11_sync_short(threshold, min_plateau)` has three inputs:

| Port (index) | Content | Note |
|---|---|---|
| `0` · `in` | $s[n]$, the complex signal | — |
| `1` · `abs` | $a[n]=s[n]s^*[n-16]$, the **complex product** (not the magnitude) | the GRC label "abs" is misleading; this is where the CFO comes from |
| `2` · `in_cor` | $c[n]=\lvert a[n]\rvert/p[n]$ | the decision metric |

### 1.1 States

```
SEARCH ──(min_plateau+1 samples with c[n] > threshold)──► COPY
   ▲                                                        │
   └──────────── d_copied == 540·80 samples ────────────────┘
```

**SEARCH**
Scans the stream and counts consecutive samples with $c[n]>\theta$. Only when the counter reaches `MIN_PLATEAU` **and** one more sample above appears does it fire — that is, in practice the block requires **`min_plateau` + 1 consecutive samples**. At that instant:

1. it computes the coarse CFO $\hat{\omega}=\arg\{a[n]\}/16$ (rad/sample);
2. it inserts the `wifi_start` tag with that value, on the output item corresponding to the start of the window;
3. it moves to COPY.

It does not consume the sample that fired: the copied stream starts exactly at it.

**COPY**
Copies up to `MAX_SAMPLES = 540 × 80 = 43 200` samples (540 OFDM symbols, 2.16 ms), applying the CFO correction:

$$s'[m] = s[m]\,e^{-j\hat{\omega}m}.$$

During the copy it keeps watching $c[n]$; if a new plateau appears **after 480 copied samples** (`MIN_GAP = 480`, 24 µs), it restarts the copy and inserts a new tag — that is, it can detect a second frame "on top of" the first.

### 1.2 Why it is a valve and not a filter

The block does not attenuate or shape: **it either delivers everything** (up to 540 symbols), **or nothing**. This has two design consequences:

- the downstream processing cost becomes proportional to the number of detected frames, not to the number of received samples;
- the "contract" with the following blocks is fragile: the window is opened by time/length, not by the actual end of the frame.

---

## 2. The meaning of the two *thresholds*

| Parameter | Effect | Trade-off |
|---|---|---|
| `threshold` ($\theta$) | level of $c[n]$ that counts as "preamble" | low → detects at worse SNR, but fires on noise/interference; high → misses weak frames |
| `min_plateau` ($m$) | no. of consecutive samples required (in practice $m+1$) | high → immune to isolated spikes, but reacts later and may lose the start of the window |

### 2.1 Choosing the threshold instead of "trial and error"

1. Measure $c[n]$ for 1 s **without frames** (payload 0 and large `pad_tail`, or simply observe the interval between frames). Record the 99.9th percentile — call it $c_{99.9}$.
2. Measure the plateau value with frames: $c_{plat}$.
3. Choose $\theta$ such that

$$\theta \in \left[c_{99.9}+3\sigma_c,\; 0.9\,c_{plat}\right],$$

which in our chain typically gives $0.45$–$0.65$. With $N_{win}=48$ and $p$ over $N_{win}+16$, **$\theta$ must be $<0.75$** (Week 1, §2.2).

### 2.2 Measured effect of varying the threshold

Conditions: full chain (simulated TX+RX, as in `master`), 20 Msps, BPSK 1/2, 10 B payload, 1 frame/100 ms, 4 s (≈40 frames), noise 0.01, $N_{win}=48$, `sync_length`=320, `delay`=320. `demo_s2` ends at `tag_dbg_short`; `master` is used to count decoded frames.

| $\theta$ | Decoded frames | Interpretation |
|---|---|---|
| 0.40 | 37 | detects everything; excessive margin, more sensitive to false alarms |
| 0.56 | 36 | practical optimum |
| 0.70 | 36 | still robust |
| 0.75 | 36 | theoretical limit $48/64$ |
| 0.78 | 0 | above the ceiling: **total failure** |
| 0.80 | 0 | total failure |

Important observation: between 0.56 and 0.75 **there is no degradation** — the plateau is flat. The failure is all-or-nothing, not gradual. A fine sweep (0.01 by 0.01) shows the abrupt transition between 0.75 and 0.78.

### 2.3 Effect of `min_plateau`

With good SNR (0.01) and $\theta=0.56$, `min_plateau` $\in\{1,\dots,6\}$ always decodes the same number of frames: the plateau has $\approx160$ flat samples, so requiring 2 or 7 makes no difference. `min_plateau` is only decisive when $c[n]$ is noisy (low SNR): there, increase it to reduce false alarms, at the cost of reacting later.

**Rule of thumb:** `min_plateau = 2` (3 samples) is the default value of the block and of the official flowgraphs; raise it to 3–4 only for noisy captures.

---

## 3. Structural limitations (and numbers)

### 3.1 Maximum window: 540 symbols

$$540\ \text{symbols} \times 80\ \text{samples} = 43\,200\ \text{samples} = 2.16\ \text{ms}.$$

At the most robust rate (BPSK 1/2, $N_{DBPS}=24$ bits/symbol), the symbols available for data are $540-5=535$ (4 preamble + 1 SIGNAL), so

$$L_{max} \approx \frac{535\cdot 24-16-6}{8} \approx 1602\ \text{bytes}.$$

Larger frames (a 2304 B PSDU, for example) are **truncated** and the FCS fails. It is a limitation of the block, not of 802.11a.

### 3.2 Back-to-back frames: `MIN_GAP = 480` samples = 24 µs

`sync_short` only accepts a new frame 480 samples after the previous *trigger*. Useful comparisons (all at 20 Msps):

| Interval | Samples | Comparison with `MIN_GAP` |
|---|---|---|
| SIFS (802.11a) | 16 µs = 320 | **< 480** |
| PIFS | 25 µs = 500 | > 480 |
| DIFS | 34 µs = 680 | > 480 |

That is: any response arriving at SIFS (ACK, CTS) arrives **closer to the end of the previous frame than `MIN_GAP` allows**, if the previous frame is short. In the original paper (fixed copy window, no re-trigger) this meant losing most CTS frames: *"we miss most of the CTS frames as the receiver is still synced on the corresponding RTS"*. The current version (`maint-3.10`) mitigates it with the re-trigger above 480 samples, but the structural limitation remains — and it is reproducible with real hardware: capture RTS/CTS from an AP and count how many CTS frames do not generate a tag.

Order-of-magnitude calculation for the RTS→CTS case at 6 Mbit/s:

- RTS: 20 B MPDU → $N_{sym}=\lceil(16+160+6)/24\rceil=8$ → $16+4+8\cdot4=52\ \mu s$
- CTS: 14 B MPDU → $N_{sym}=\lceil(16+112+6)/24\rceil=6$ → $16+4+6\cdot4=44\ \mu s$
- The CTS starts $52+16=68\ \mu s$ (1360 samples) after the start of the RTS.

Since $1360 > 480$, the current implementation **can** re-trigger on the CTS; the paper's version, with a fixed window, cannot. Documenting this difference is more rigorous than repeating the limitation without dating it.

### 3.3 Range of the CFO estimate

$$\hat{\omega}=\frac{\arg\{a\}}{16},\quad \arg\in(-\pi,\pi]
\;\Longrightarrow\;
|\Delta f|<\frac{f_s}{2\cdot16}=625\ \text{kHz}.$$

Real crystals: $\pm20$ ppm at 5 GHz = $\pm100$ kHz per side → up to 200 kHz of offset, comfortably within range. At 2.4 GHz it is even less critical.

### 3.4 DC *offset* and interference

A constant DC *offset* $d$ produces $a[n]\approx|d|^2$ with $p[n]\approx|d|^2$ → $c\approx1$ **in silence**, that is, it fires permanently. This is why the Pluto has `bbdc`/`quadrature` and why a real receiver needs to remove DC before the detector. Periodic interference (another 802.11, Bluetooth) can mimic the STS and cause false triggers.

---

## 4. A case in which the detector breaks (and how to demonstrate it)

**Experiment 1 — failure due to threshold.** With `threshold = 0.80`, `c[n]` still shows the plateau at 0.75, but `Tag Debug` stays empty and `msg_dbg`/`decode` produce nothing. It is the cleanest demonstration that the *threshold* is relative to the normalisation (§2.2).

**Experiment 2 — false alarms.** With `threshold = 0.30` and noise 0.05, `tag_dbg_short` shows more tags than frames sent — triggers inside the same frame and on noise. In the full chain, 26 decodes were measured for ≈15 frames (1.5 s window): the excess comes from multiple triggers and from noise. Cost: wasted CPU and duplicate PDUs at the output.

**Experiment 3 — gain.** Lowering `gain` to 0.01 with noise 0.5 lowers the effective SNR: $c[n]$ no longer reaches the plateau and detection stops, even though the signal is "there". It shows that the normalisation removes the dependence on **scale**, but not on **SNR**.

**Experiment 4 — back-to-back frames.** Reducing `pad_tail` to 0 brings the simulated frames closer together; as long as the interval between *triggers* exceeds 480 samples, everything works. To reproduce the paper's failure, a generator that emits a response at SIFS to a short frame is needed — this is not possible with the 802.11a *mapper* of this flowgraph (the minimum frame already lasts 24 µs). It is left as an experiment for real hardware.

---

## 5. Flowgraph map

| Block | Function | What to observe |
|---|---|---|
| `sync_short` | the valve (SEARCH/COPY) | no. of tags per second |
| `tag_dbg_short` | prints `wifi_start` | **tag value = coarse CFO in rad/sample** ($\times f_s/2\pi$ gives Hz) |
| `sink_c`, `sink_p` | metric and power | plateau vs noise |
| `gain_block`, `channel` | gain before the noise | effect of SNR |
| `threshold`, `min_plateau` | sliders | real-time sweep |

`Tag Debug` shows lines like (actual GNU Radio 3.10 format):

```
Offset: 0  Source: sync_short  Key: wifi_start  Value: 0.00149614
```

With no CFO injected, the value is on the order of $10^{-3}$ rad/sample (≈5 kHz — noise residue). With `cfo_hz = 100 kHz` in `master`, it rises to ≈0.0314 rad/sample; multiplying by $f_s/(2\pi)$ gives back the 100 kHz.

---

## 6. Critical analysis: what to expect and why

- **Flat plateau → binary decision.** The metric has no "graceful degradation": at high SNR, any $\theta<0.75$ gives the same result. Only near the ceiling or at low SNR does the value matter.
- **The valve dominates the cost.** 540 symbols per detection = 43 200 samples downstream even if the frame has 20 symbols. It is the price of not knowing the length before decoding SIGNAL.
- **The tag is the interface.** All fine synchronisation (Week 3) depends on the tag being in the right place; an error of a few samples in the *trigger* propagates to the symbol alignment.
- **False positives are not harmless.** Each false trigger feeds `sync_long`, which spends 320+ samples and may send garbage to the equalizer; with a low `threshold`, the number of duplicate PDUs grows.

---

## 7. Checklist and suggested commits

- [ ] Explain the SEARCH/COPY machine and the role of the three ports
- [ ] Justify `threshold < 0.75` with the normalisation used
- [ ] Table of the `threshold` sweep (our own data)
- [ ] At least one failure case demonstrated (high threshold or low gain)
- [ ] Calculations of `MIN_GAP` vs SIFS and of the CFO range

```
s2: instrumented sync_short (tags + c[n]) in the simulated flow
s2: threshold sweep 0.3-0.9 and analysis of the 0.75 ceiling
s2: failure case with threshold 0.8 (no tags)
s2: analysis of MIN_GAP=480 vs SIFS and of the 540-symbol limit
```
