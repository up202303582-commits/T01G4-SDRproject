# Week 7: Decoding the payload

Week 7 of the guide is not about new front-end blocks: the receiver already prints frames, so the week is spent opening `OFDM Decode MAC` and following the payload bit by bit. Section 2.8 of the paper is one paragraph long; the questions behind it — how the 48 subcarriers of a symbol become bits, why the bits are shuffled back, and how the receiver guesses a scrambler state that is never transmitted — are answered here with the flowgraph [demo_s7_decode_payload.grc](../demo_s7_decode_payload.grc), with the C++ of `lib/decode_mac.cc` and with measurements taken on that demo.

## 1. Objectives

- Identify the abstract receiver blocks inside `OFDM Decode MAC`: demapper, de-interleaver, Viterbi decoder with depuncturing, descrambler, FCS check.
- Answer how many constellation symbols are demodulated at once, why, and what can be changed.
- Understand the digital demodulation itself: what enters the block, what leaves it, and how the conversion is done.
- Understand de-interleaving and find the code that implements it.
- Understand scrambling and descrambling, and how the receiver recovers the LFSR state without being told.
- **To hand in:** the demo running with the console showing `encoding / length / symbols` per frame, one screenshot of the constellation plus the PDU dump, and the table of `n_sym` against MCS.

## 2. Background used

**The block is a frame buffer with a decoder at the end.** `decode_mac` takes an input signature of 48 bytes — one equalised OFDM symbol, one byte per data subcarrier — and has no stream output, only an `out` message port. Every item is copied into `d_rx_symbols[copied * 48]` and `copied` is incremented; when `copied` reaches `n_sym`, `decode()` runs once for the whole frame. That single design decision answers half of the week's questions: the receiver is not symbol-synchronous in the decoder, it is *frame*-synchronous, and the number of symbols is not a parameter of the block.

**Where `n_sym` comes from.** The equaliser decodes the SIGNAL field and attaches `frame bytes` (the LENGTH in bytes) and `encoding` (the RATE) as stream tags. `decode_mac` reads both from the tag dictionary of the frame's first symbol and computes

`n_sym = ceil((16 + 8 · psdu + 6) / n_dbps)`

with the 16 service bits, the 6 tail bits and `n_dbps` from the rate. Nothing in the chain is configured for a rate: change the MCS at the transmitter and the receiver follows, because the number travels in the frame.

**Hard decisions, not soft ones.** The equaliser hands over constellation *indices*, not complex points: one byte per subcarrier holding `n_bpsc` bits (1 for BPSK, 2 for QPSK, 4 for 16QAM, 6 for 64QAM). `decode_mac` unpacks them with `!!(d_rx_symbols[i] & (1 << k))`, which throws away every trace of confidence before the Viterbi sees it. This is the honest reading of the code, and it differs from the "soft bits" label used in earlier notes: the 2 dB that soft metrics would buy are still on the table.

**Scrambling.** The 802.11a scrambler is a 7-bit LFSR with `x⁷ + x⁴ + 1`, seeded pseudo-randomly per frame. It exists so that user data — long runs of zeros, repeated patterns — does not produce spectral lines and does not upset the AGC of the receiver. The seed is not a field: it is not transmitted.

**De-interleaving.** Two cascaded permutations per symbol (equation 17 of the standard), with `s = max(n_bpsc/2, 1)`:

```
first[j]  = s·(j/s) + ((j + floor(16j/n_cbps)) mod s)
second[i] = 16i − (n_cbps−1)·floor(16i/n_cbps)
```

The transmitter writes `out[k] = in[second[first[k]]]`; the receiver inverts it with `out[second[first[k]]] = in[k]`. Its purpose is to turn a burst of errors in time or frequency into isolated errors spread over the convolutional code, where the Viterbi can still repair them.

## 3. Work done

### 3.1 The demo flowgraph

`demo_s7_decode_payload.grc` (54 blocks) is the simulation pattern of weeks 5 and 6 with the payload end instrumented. `mac_tx` builds a frame with a known payload, `mapper` runs the 802.11a transmit chain (scramble, convolutional coding, puncturing, interleaving, mapping), `ifft` and `cp` build the OFDM symbols and an additive noise channel closes the loop. The receive side is the full chain of the project: `c[n]`, `sync_short`, `sync_long`, `fft`, `frame_equalizer` and `decode_mac`, followed by `msg_dbg` (the PDU dictionary) and a `pcap` sink. All twelve parameters are plain `variable` blocks, not `variable_qtgui_range`/`chooser` widgets: in GNU Radio Companion a widget applies each change while the flowgraph runs by calling block setters (`set_noise_voltage`, `set_algorithm`, `set_taps`), and those take the block mutex that the flow worker holds — which is what froze the window when dragging a slider or pressing Stop/Run. The workflow is edit-then-Run, as for `nwin` and `threshold` in the master.

A `throttle` at `samp_rate` closes the chain right after the channel, as in the master, so the flow can never run above the 802.11a/g rate. The channel model is not a free-running source — it only adds noise to the samples it receives — so between frames the chain is idle and the throttle does not change the frame count (81 before, 83–84 after).

Four notes on the canvas follow the four stages: demodulation, de-interleaving, descrambling and the FCS.

### 3.2 The four stages, read from the code

| Stage | What the code does | Where |
|---|---|---|
| Demapping | unpacks `n_bpsc` bits from each of the 48 bytes, symbol after symbol | `decode_mac_impl::decode()` |
| De-interleaving | applies the inverse of the two permutations, per symbol, `n_cbps` bits at a time | `decode_mac_impl::deinterleave()` |
| Depuncturing + Viterbi | rate 1/2 mother code, `K = 7`; punctured bits are inserted as erasures before decoding | `viterbi_decoder` |
| Descrambling | takes the first 7 decoded bits as the LFSR state, then runs `x⁷+x⁴+1` | `decode_mac_impl::descramble()` |

The descrambler deserves a second look, because it is the neatest trick of the section:

```cpp
for (int i = 0; i < 7; i++)
    if (decoded_bits[i]) state |= 1 << (6 - i);   // the first 7 bits ARE the seed
for (int i = 7; i < psdu_size*8 + 16; i++) { ... }
```

The standard forces the 16 SERVICE bits to zero. For the first seven bits of the PSDU the scrambler output is therefore `feedback XOR 0`, that is, the feedback itself — so the received bits spell out the state, most significant bit first. No negotiation, no control field, no search over 127 candidates.

The same reading answers the FCS question: after descrambling, `decode_mac` runs CRC-32 over the PSDU (`psdu_size` bytes, SERVICE excluded) and compares the remainder with `0x2144DF1C`. A single wrong bit anywhere in the frame kills it, and the PDU that leaves the block has `psdu_size − 4` bytes: the FCS is verified here and never reaches the pcap.

### 3.3 Interleaver permutations, checked numerically

Both permutations are bijections for all eight rates (48/48, 96/96, 192/192 and 288/288 distinct positions, computed from the formulas above), so de-interleaving loses no bit — it only reorders. For the two BPSK/QPSK cases with `s = 1`:

| k | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| BPSK 1/2 → position | 0 | 16 | 32 | 1 | 17 | 33 | 2 | 18 | 34 | 3 |
| QPSK 1/2 → position | 0 | 16 | 32 | 48 | 64 | 80 | 1 | 17 | 33 | 49 |

That is also why an error in this step is so destructive: a wrong permutation compiles, runs, and fails the FCS on every single frame.

## 4. Results

### 4.1 Symbols per frame against MCS

Ten seconds per point, `payload_len = 10` so the PSDU is 38 bytes (24 of MAC header, 10 of payload, 4 of FCS):

| `encoding` | MCS | `n_sym` | Frames in 10 s |
|---|---|---|---|
| 0 | BPSK 1/2 | **14** | 81 |
| 2 | QPSK 1/2 | **7** | 78 |
| 3 | QPSK 3/4 | **5** | 79 |
| 4 | 16QAM 1/2 | **4** | 81 |
| 6 | 64QAM 2/3 | **2** | 81 |

Every value satisfies `ceil((16 + 8·38 + 6)/n_dbps)`, is obtained by editing `encoding` and running again, and appears in the console as `decode_mac :info: encoding: N - length: 38 - symbols: n_sym`, immediately followed by `parse_mac :info: length: 34`. The frame rate is flat because the transmitter strobes every 100 ms; the MCS changes the duration of the frame, not how many are sent.

### 4.2 The noise sweep

Same demo, BPSK 1/2, ten seconds per point:

| `noise` | 0.05 | 0.30 | 0.45 | 0.60 | 0.70 | 0.80 | 0.90 |
|---|---|---|---|---|---|---|---|
| Frames decoded | 81 | 83 | 81 | 80 | 44 | 4 | 0 |
| Reported `snr` | ~26 dB | ~20 dB | ~13 dB | ~5.6 dB | — | — | — |

At `noise = 0.9` the detector no longer opens and nothing is decoded; at 0.6 the receiver still delivers 80 frames in 10 s. No frame with a bad FCS appeared at any point: a frame either survives the CRC or never becomes a PDU. That makes the pcap a conservative measurement — its frame count is the number of frames that were *perfect*, not the number that were received.

[Add here the GNU Radio screenshot of the constellation and the console lines `encoding / length / symbols`, as in the previous weeks.]

## 5. What can and cannot be changed

The guide asks whether the number of symbols demodulated at once can be changed. It cannot, for three reasons that are worth stating together:

- the input signature is fixed at 48 items (one equalised symbol);
- `n_sym` is derived per frame from the SIGNAL tags, not stored as a settable member;
- the block exposes no public setter for it (unlike `frequency` in the Pluto source, or `threshold` in `sync_short` in the earlier weeks).

What *can* be changed from outside is the frame itself — `payload_len` and the MCS — and the receiver follows. Decoding the frame incrementally (or stopping early when the CRC already fails) would need a new block; it is listed as follow-up work.

## 6. Limitations observed

- **Hard-decision Viterbi.** The confidence of the equaliser is discarded at unpacking time, so the ~2 dB that soft metrics would recover are not available in this chain.
- **All-or-nothing frames.** CRC-32 over the whole PSDU means one wrong bit discards the frame; there is no partial payload and no retransmission at this layer.
- **Frame-at-a-time decoding.** Nothing is produced until `n_sym` symbols have arrived; a 1500-byte payload at BPSK 1/2 needs about 500 symbols before the first result.
- **The seed is assumed, not estimated.** A transmitter that does not respect the 16 zero SERVICE bits (non-compliant) is undecodable.
- **802.11a/g/p only.** No HT/VHT, no LDPC, no aggregation.
- **No burst experiment.** The transmit interleaver lives inside `mapper` and cannot be switched off, so the classic "errors before/after de-interleaving" comparison is not possible in this flowgraph.

## 7. Files

| File | What it is |
|---|---|
| [`demo_s7_decode_payload.grc`](../demo_s7_decode_payload.grc) | the week's demo: simulated transmitter, real receiver, `decode_mac` instrumented with `msg_dbg` and `pcap` |
| `Master/master.grc` | the receiver over a recording; the demo uses the same chain |
| `Master/master.grc` (`pluto` group) | the Pluto source sits in the same flowgraph — `E` to enable it, `D` to disable the others (optional, beyond the guide) |
| `demo_s7_pluto_deteccao.grc` | 22-block hardware demo: Pluto into `\|rx\|` and `c[n]`, no decoding |

The PlutoSDR material from the previous version of this page is kept in `Master/master_pluto.grc` and `demo_s7_pluto_deteccao.grc` as an appendix to the project; it belongs to the interoperability work of Week 8, not to the payload decoding of Week 7.

## 8. Next steps

- Try the receiver against a real access point (Week 8, Section 8 of the paper) and compare the decoded payloads with the pcap of a laptop capture on the same channel.
- Replace the hard-decision Viterbi with a soft-input one and measure the gain on the noise sweep of Section 4.2 — it is the experiment that quantifies the 2 dB.
- Use the `csi` vector of the PDU metadata (48 complex values per frame) to plot the channel per subcarrier.
