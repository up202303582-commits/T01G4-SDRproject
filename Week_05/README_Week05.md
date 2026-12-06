# Week 5 — SIGNAL field, *stream tags* and *soft-bits*

> **CDIG 2025/26 · SDR Project · IEEE 802.11a/g/p OFDM receiver in GNU Radio**
> Basis: Bloessl *et al.* (SRIF'13), section 2.7
> Flowgraph: [`demo_s5_decode_signal.grc`](demo_s5_decode_signal.grc)

Until now the receiver knew *where* the frame starts, but not *how long* it lasts or *how* it is modulated. That information is in the first symbol after the preamble: the **SIGNAL field**. This week is about decoding it and understanding how that decision travels through the stream in the form of *tags* and "soft" values.

---

## 1. Anatomy of the SIGNAL field

A single OFDM symbol, always in **BPSK with a rate-1/2 convolutional code** (24 information bits → 48 coded bits → 48 data subcarriers × 1 bit):

| Field | Bits | Position | Content |
|---|---|---|---|
| RATE | 4 | 0–3 | MCS scheme (see table) |
| Reserved | 1 | 4 | 0 |
| LENGTH | 12 | 5–16 | PSDU length **in bytes** (max. 4095) |
| Parity | 1 | 17 | even parity over bits 0–16 |
| Tail | 6 | 18–23 | zeros that close the Viterbi trellis |

### 1.1 RATE table

The 4 bits are transmitted from least significant to most significant; the implementation code rebuilds the integer `r` with `r |= bit_i << i`:

| RATE (R1..R4) | `r` | Data rate | Modulation | Rate | $N_{DBPS}$ (bits/symbol) |
|---|---|---|---|---|---|
| 1101 | 11 | 6 Mbit/s | BPSK | 1/2 | 24 |
| 1111 | 15 | 9 Mbit/s | BPSK | 3/4 | 36 |
| 0101 | 10 | 12 Mbit/s | QPSK | 1/2 | 48 |
| 0111 | 14 | 18 Mbit/s | QPSK | 3/4 | 72 |
| 1001 | 9 | 24 Mbit/s | 16-QAM | 1/2 | 96 |
| 1011 | 13 | 36 Mbit/s | 16-QAM | 3/4 | 144 |
| 0001 | 8 | 48 Mbit/s | 64-QAM | 2/3 | 192 |
| 0011 | 12 | 54 Mbit/s | 64-QAM | 3/4 | 216 |

> The `frame_equalizer` log (with `debug=True`) prints the data rates of the **10 MHz** variant — `Encoding: 3/4.5/6/9/12/18/24/27 Mbit/s` — because it uses the same RATE codes with half the bandwidth. For 20 MHz the values in the table apply (6…54 Mbit/s): it is not a decoding error, it is the log label.

### 1.2 Why this information is indispensable

Without SIGNAL, the receiver does not know:

- how many bits each subcarrier carries (1, 2, 4 or 6) → it cannot demodulate;
- how to undo the *interleaving* (the pattern depends on $N_{BPSC}$ and $N_{CBPS}$);
- which bits were punctured (*puncturing*) → it cannot rebuild the trellis;
- **how many symbols** belong to the frame → it does not know when to stop.

And that is why SIGNAL is transmitted at the **most robust** MCS and protected by a parity bit: an error here invalidates the whole frame, while an error in the data can be corrected by FCS/retransmission.

Number of data symbols:

$$N_{sym}=\left\lceil\frac{16+8\cdot L+6}{N_{DBPS}}\right\rceil,$$

where 16 bits are the SERVICE field and 6 the *tail*. Total duration:

$$T_{frame}=16\ \mu s\;(\text{preamble})+4\ \mu s\;(\text{SIGNAL})+N_{sym}\cdot4\ \mu s.$$

Example: 38 B MPDU (24 header + 10 payload + 4 FCS) at 6 Mbit/s → $L=38$ → $N_{sym}=\lceil(16+304+6)/24\rceil=14$ → $T=16+4+56=76\ \mu s$.

---

## 2. Where it is decoded (and what that implies)

In the paper, SIGNAL has its own block (`OFDM Decode Signal`) that annotates the stream with an `(encoding, length)` tag. In the current implementation this function is **inside `frame_equalizer`**:

1. at the symbol with index 2 (`d_current_symbol == 2`), the equalizer treats the 48 values as BPSK 1/2;
2. it undoes the *interleaving* with the fixed 48-position SIGNAL pattern;
3. it decodes with Viterbi (rate 1/2, no puncturing);
4. it checks the parity: `parity = XOR(bits[0..16])` vs `bits[17]`;
5. it extracts `LENGTH` from bits 5–16 and computes `d_frame_symbols` and `d_frame_encoding`.

If the parity fails, it prints `SIGNAL: wrong parity` (visible with `debug=True` in the equalizer) and does **not** inject the tags — `decode_mac` has no way of knowing the length and the frame is lost silently.

### 2.1 The tags the equalizer injects

As soon as SIGNAL is validated, the equalizer adds a metadata dictionary to the output item:

| Tag | Type | Origin / meaning |
|---|---|---|
| `frame bytes` | uint64 | LENGTH (PSDU bytes) |
| `encoding` | uint64 | MCS index 0–7 (BPSK 1/2 … 64-QAM 3/4) |
| `snr` | double | SNR estimated by the equalizer |
| `nominal frequency` | double | nominal frequency ($f_c$) |
| `frequency offset` | double | CFO in **Hz**, computed from the `wifi_start` tag |
| `beta` | double | common phase corrected in the last symbol (rad) |
| `csi` | c32vector(52) | estimated channel response per subcarrier |

These tags are the modern equivalent of the "tag with encoding and length" described in the paper, and they are also the raw material for Wireshark (via the PDU metadata) and for the quality metrics.

### 2.2 The two `wifi_start` tags

| Origin | Value | Units |
|---|---|---|
| `sync_short` | $\hat{\omega}_{short}$ | rad/sample |
| `sync_long` | $\hat{\omega}_{short}-\hat{\omega}_{long}$ (residual) | rad/sample |

Conversion: $\Delta f[\text{Hz}]=\omega\cdot f_s/(2\pi)$. The equalizer uses exactly this expression (`value * d_bw / (2π)`) — with `bw` = sampling rate.

---

## 3. *Soft-bits*: what comes out of the equalizer

`frame_equalizer` does not deliver constellation points: it delivers **48 8-bit integers per symbol** (`byte`, vlen 48). Each value is the quantisation of a channel observation:

- the **sign** says which bit is most likely;
- the **magnitude** says how far the point is from the decision boundary (confidence).

For BPSK in Gaussian noise, the optimal value is the *log-likelihood ratio*:

$$\Lambda=\ln\frac{P(b=0\mid y)}{P(b=1\mid y)}=\frac{2y}{\sigma^{2}},$$

so the 8-bit quantisation preserves the essential information. Viterbi works directly with these metrics; using "hard" decisions (sign only) typically costs **~2 dB** of SNR.

That is why `decode_mac` receives `byte vlen 48` and not `complex vlen 48` — the decision has already been taken and quantised, but the confidence was preserved. `tag_dbg_eq` in the demo shows the tags associated with each symbol; `msg_dbg` shows the metadata of the final PDU.

---

## 4. What the demo shows

| Element | What it is for |
|---|---|
| `tag_dbg_eq` (on the `eq` output) | lists `frame bytes`, `encoding`, `snr`, `frequency offset`, `csi` per frame |
| `msg_dbg` (`decode` → message debug) | dictionary of the PDU delivered to the MAC |
| `decode` with `log=True` | one line per decoded frame (success) |
| `const_post` | constellation of the 48 data points (Week 4) |

### 4.1 Experiments

1. **Valid vs invalid SIGNAL.** Raise the noise until the frame stops decoding. With `debug=True` in the equalizer, `SIGNAL: wrong parity` is seen *before* any payload error: SIGNAL is the first to fail because the whole frame depends on it.
2. **Consistent LENGTH.** Change `payload_len` and confirm that `frame bytes` grows by exactly `payload_len + 28` (24 header + 4 FCS). Note: the PDU delivered to the MAC has `payload_len + 24` bytes — the FCS is checked and removed by `decode_mac`.
3. **Consistent encoding.** Change the MCS in the selector and confirm that the `encoding` tag follows (0…7).
4. **CFO in Hz.** With `master` and `cfo_hz = 50 kHz`, read `frequency offset` and compare with the injected value (the estimate should be of the same order of magnitude).
5. **Soft vs hard.** Add a `blocks_file_sink` (type byte, vlen 48) to the `eq` output and save 48 bytes per symbol; then, offline, compare a Viterbi with soft metrics and another with hard decisions. This is the experiment that quantifies the ~2 dB.

---

## 5. Critical analysis

- **SIGNAL is the single point of failure.** A 1-bit error out of 24 invalidates a 1500-byte frame. The redundancy is minimal (1 parity bit does not correct, it only detects); the robustness comes from the low MCS and the low number of bits.
- **Tags are the backbone.** Without the tags, `decode_mac` does not know where the frame starts or how many symbols to read. Debugging an OFDM receiver is, to a large extent, following tags: `wifi_start` → `frame bytes`/`encoding` → PDU.
- **`csi` is hidden gold.** The per-subcarrier channel response makes it possible to compute per-subcarrier SNR, detect fading and compare equalization algorithms — it is the basis of any serious performance analysis.
- **Are 8 bits enough?** For BPSK/QPSK yes; for 64-QAM, at low signal-to-noise ratios, 8-bit quantisation introduces a measurable loss. It is a limitation worth mentioning.

---

## 6. *Problem solving*

| Symptom | Probable cause | Check |
|---|---|---|
| Detects (`wifi_start`) but there is no `frame bytes` | SIGNAL parity failed | `debug=True` in the equalizer |
| `frame bytes` correct but nothing decodes | tag MCS not supported / corrupted payload | `encoding` in the tag; SNR |
| All tags at 0 | equalizer processing noise (false trigger) | count tags vs frames |
| PDU with metadata but no bytes | `msg_dbg` only shows the dictionary | connect `en_uvec`/see `parse_mac` |
| Absurd `frequency offset` | `sync_long` tag with wrong `delay` | Week 3 |

---

## 7. Checklist and suggested commits

- [ ] Complete RATE table (bits, `r`, data rate, modulation, $N_{DBPS}$)
- [ ] Explanation of LENGTH, parity and tail
- [ ] Formula for $N_{sym}$ and numerical example
- [ ] List of the tags injected by the equalizer
- [ ] Distinction between `sync_short` and `sync_long` tags
- [ ] Justification of the *soft-bits* (LLR, ~2 dB)

```
s5: equalizer tags (frame bytes, encoding, snr, cfo, csi) in tag debug
s5: description of SIGNAL (RATE/LENGTH/parity) and its decoding
s5: dump of the 48 soft-bits per symbol for offline analysis
s5: SIGNAL parity failure case
```
