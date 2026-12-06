# CHANGELOG — *master* flowgraph (v1 → v10)

> **CDIG 2025/26 · SDR Project · OFDM IEEE 802.11a/g/p receiver in GNU Radio**
> Reference version: GNU Radio **3.10.12** + `gr-ieee802-11` (build 2025-09) + `gr-foo`
> **From v10 on:** the master no longer simulates and reads **recorded IQ** instead (file source, complex64 at 20 Msps). It compiles with `grcc` (0 errors) and runs without hardware; installation and start-up are automated in `setup.ps1`/`setup.sh` and `run.ps1`/`run.sh` (see `README_MASTER.md`).

> **Single version.** This folder delivers only the final flowgraph — `Master/master.grc`. The intermediate versions (v1–v5) were removed from the repository; the record of what each one added is kept here.

## How to use

```bash
Master\setup.ps1                       # installs everything on a new machine (Linux: bash Master/setup.sh)
Master\run.ps1                         # generates the .py and runs it (Linux: bash Master/run.sh)
gnuradio-companion Master/master.grc   # or open in GRC and press Run
```

The flowgraph is **self-contained**: the default input is `recordings/clip_ch6_20msps.bin` (12 MB, inside the repository, run in a loop). The full recordings (1.6 GB each) stay out of git; `tools/point_input.py` points `input_file` to any of them. **GNU Radio 3.10 + gr-ieee802-11 + gr-foo** are needed (`setup` takes care of that).

---

## Summary table

| Version | Adds | New parameters | Status |
|---|---|---|---|
| **v1** | Schmidl & Cox chain + $c[n]$ and $p[n]$ probes | `N_win`, `noise`, `gain`, `payload_len`, `interval`, `pad_tail` | ✅ compiles · ✅ detects and decodes |
| **v2** | `sync_short` + tags + detection diagnostics | `threshold`, `min_plateau`, `encoding` | ✅ compiles · ✅ threshold sweep measured |
| **v3** | `sync_long` + delayed branch + *matched filter* peaks | `sync_length`, `delay`, `cfo_hz` (master only) | ✅ compiles · ✅ SL/delay measured |
| **v4** | FFT + equalizer + pre/post constellations + spectrum | `algo` (LS/LMS/COMB/STA) | ✅ compiles · ✅ MCS×noise measured |
| **v5** | `decode_mac` + metadata + per-symbol tags + pcap | — | ✅ compiles · ✅ valid PDUs |
| **v6** | `parse_mac` → pcap + Socket PDU TCP | port 52001 | ✅ compiles · ✅ pcap/socket |
| **v7** | simplification: only post-equalizer constellation + 6 parameters | — | ✅ compiles · ✅ 60–80 PDUs/8 s |
| **v8** | received signal, `c[n]`, constellation with markers + throttle | `payload_len` (10–1500 B) | ✅ compiles · ✅ responsive GUI |
| **v9** | noise 0–1.0 (crosses the cliff) + measured experiment matrix | — | ✅ compiles · ✅ 0 frames above 0.8 noise |
| **v10** | **real recordings**: file source, TX chain removed, real gain, pcap fixed, automatic setup/run | `S&C window`, `Threshold`, `RX gain` | ✅ compiles · ✅ 93 frames/15 s from the clip |

---

## v1 — functional base + Week 1 instrumentation

**Goal.** Have a flowgraph that generates 802.11a frames and shows the detection metric, without hardware.

**Delta from v0 (initial project).** The original project depended on the Pluto and on `.cfile` files; here the transmitter is synthesised in GRC (`ieee802_11_mac` → `ieee802_11_mapper` → allocator → IFFT → CP) and the channel is AWGN. The detection chain uses the same equations (1)–(3), with the **implementation's normalisation** ($p$ over $N_{win}+16$).

**What to observe.** $c[n]$ with a plateau at $\approx0.75$ and noise at $\approx0.11$; $p[n]$ with a 64-sample ramp.

**Verification.** Measured $c_{max}$: 0.497 / 0.668 / 0.755 for $N_{win}=16/32/48$ — matches the ceiling $N/(N+16)$.

**Runtime fix.** `foo_packet_pad2` is a *tagged stream* block and needs an output buffer with room for the whole frame plus `pad_front`/`pad_tail`; with the default buffer the thread aborts with `Buffer too small for min_noutput_items` and the flowgraph stops silently. All flowgraphs have `minoutbuf = 65536` on the `pad` block.

**Known limitation.** The division by $p$ has no guard: in absolute silence, $c[n]$ can be `inf`/`nan`.

---

## v2 — dynamic control of `threshold`, gain and Sync Short diagnostics

**Goal.** Turn the metric into a decision and be able to vary the parameters in real time.

**Delta.** `ieee802_11_sync_short` comes in with `threshold` and `min_plateau` on *sliders*; the gain is now applied **before** the noise (emulates the LNA); `Tag Debug` shows `wifi_start` and its value (coarse CFO in rad/sample).

**Measurements (4 s ≈ 40 frames, BPSK 1/2).**

| `threshold` | 0.40 | 0.56 | 0.70 | 0.75 | 0.78 | 0.80 |
|---|---|---|---|---|---|---|
| frames | 37 | 36 | 36 | 36 | 0 | 0 |

**Documented conclusion.** The ceiling $48/64=0.75$ explains the total failure above 0.75 — it is not "bad luck" or noise.

**Known limitation.** `N_win` cannot be applied live (the taps are computed at construction): changing the slider requires restarting the flowgraph.

---

## v3 — Sync Long, variable delay and peak visualisation

**Goal.** Align symbols and correct the fine CFO, with Figure 3 instrumentation.

**Delta.** `sync_long`, the delayed branch (`delay`) and a probe with the **64 LTS coefficients** (`ltf_mf` → `sink_ltf`) come in, reproducing the two peaks 64 samples apart. The master adds `cfo_hz`, injected in the channel.

**Measurements (4 s).**

| `sync_length` (with `delay` = SL) | 200 | 216 | 224 | 240 | 320 | 480 |
|---|---|---|---|---|---|---|
| frames | 0 | 0 | 36 | 36 | 36 | 36 |

| `delay` (SL = 320) | 240 | 300 | 320 | 340 | 400 |
|---|---|---|---|---|---|
| frames | 0 | 0 | 35 | 20 | 0 |

**Documented conclusion.** $D = \text{SYNC\_LENGTH}$ is an invariant of the block; the minimum SL at 20 Msps is 224 samples (2.8 symbols). The pair (320, 240) — common in lab flowgraphs — **does not work**.

**Known limitation.** With a very large `cfo_hz` (> 300 kHz) the coarse estimate enters the ambiguity zone ($\pm f_s/32$).

---

## v4 — FFT, equalizer and constellations

**Goal.** See the signal in the frequency domain and compare algorithms/constellations.

**Delta.** `stream_to_vector(64)` → `fft_vxx` → `frame_equalizer`; `const_pre` (64 bins before the equalizer), `const_post` (48 points delivered by the `symbols` message), `spec` (spectrum) and the `algo` selector (LS/LMS/COMB/STA).

**Measurements (3 s ≈ 30 frames).**

| MCS | noise 0.10 | 0.30 | 0.50 |
|---|---|---|---|
| BPSK 1/2 | 27 | 27 | 27 |
| QPSK 1/2 | 27 | 27 | 19 |
| 16-QAM 1/2 | 27 | 7 | 0 |
| 64-QAM 2/3 | 26 | 0 | 0 |

**Documented conclusion.** The paper's limitation (magnitude equalization) no longer prevents QAM in a flat channel, but it translates into a **4–6 dB higher sensitivity per step**. This is the correct reading to put in the report.

**Known limitation.** `const_post` only receives data symbols (SIGNAL is not published in the `symbols` message).

---

## v5 — tag debug, SIGNAL and *soft bits*

**Goal.** Close the chain up to the PDU and make the SIGNAL information visible.

**Delta.** `decode_mac` (with `log=True`), `msg_dbg` (PDU metadata) and `tag_dbg_eq` (per-symbol tags: `frame bytes`, `encoding`, `snr`, `frequency offset`, `csi`) come in. The pcap is now written.

**What to observe.** `frame bytes = payload_len + 28` (24 B header + 4 B FCS); `encoding` follows the chosen MCS; with injected CFO, `frequency offset` is in the right order of magnitude.

**Known limitation.** `decode_mac` is monolithic: there is no way to inject an alternative Viterbi without changing the C++ code (candidate for a "new block" in a later phase).

---

## v6 — complete receiver with Socket PDU/Wireshark

**Goal.** Final version (up to Week 6): everything the previous weeks ask for, in a single flowgraph.

**Delta.** `parse_mac` → `foo_wireshark_connector` (pcap, DLT 127) + `network_socket_pdu` (TCP 52001). Complete parameter panel.

**Verification.** 36–37 frames per 4 s at BPSK 1/2 with noise 0.01; 34 B PDUs (10 B payload, FCS removed) with `src 23:23:…` and `dst 42:42:…`; pcap readable in Wireshark (Data, subtype 0x20).

**Known limitations.**
- no radiotap header → the pcap does not carry RSSI/SNR;
- one pcap file per run (`append=False`);
- the socket is a TCP server: whoever connects has to do so after the flowgraph starts.

**How to see it in Wireshark.** The `pcap` is written to `cdig_80211a.pcap` in the **working directory** of the run; open that file in Wireshark (`wlan.fc.type_subtype == 0x20`). The TCP socket `127.0.0.1:52001` is **not** read by Wireshark — Wireshark does not connect to sockets: for the socket a client is needed (`nc 127.0.0.1 52001`). Verified with `tshark -r`: 113 frames of 51 B, `radiotap → wlan → llc → data`, FC `0x0008`.



---

## v7 — simplified final version

**Goal.** A flowgraph with only what decides the result: decode frames and see the constellation, changing few parameters. v6 was good to explain each block, but it had six plots and four tag *debugs* that do not change the result.

**Removed from v6 (17 blocks, 10 connections):** `ltf_mf` + `ltf_mag` + `sink_ltf` (Figure 3), the `c[n]` (`sink_c`) and `p[n]` (`sink_p`) plots, `const_pre` + `v2s_pre`, the `spec` spectrum and `tag_dbg_short` / `tag_dbg_long` / `tag_dbg_eq`. The Schmidl & Cox chain (`mult`, `conj`, `d16`, `ma_c`, `mag_c`, `mag2`, `ma_p`, `div`) **stays**: it is a required input of `sync_short` (3 ports), it just no longer has a plot.

**What stayed on the panel (6 controls):** `MCS`, `Equalizador`, `Ruido`, `Ganho RX`, `CFO` and `Threshold`. Fixed as canvas variables (values already measured): `N_win=48`, `min_plateau=2`, `sync_length=delay=320`, `payload_len=10 B`, `interval=100 ms`, `pad_tail=4000`.

**Visible result:** post-equalizer constellation of 48 points (the pre-FFT cloud was removed — it showed 64 bins, including nulls and pilots), PDUs on the console (`pdu length`) and `cdig_80211a.pcap`.

**Experiment matrix.**

| Vary | What to look at | Reading |
|---|---|---|
| MCS | constellation (2/4/16/64 points) and number of PDUs | one QAM step costs ~4–6 dB |
| Noise | spread of the points | from ~0.5 (BPSK 1/2) frames stop coming out |
| RX gain | constellation and count | the detector is gain-invariant (normalised c[n]) |
| CFO | points rotating / in a circle | residual CFO degrades the phase until the equalizer loses *lock* |
| Threshold | number of detected frames | above 0.75 (= N_win/(N_win+16)) it never detects |
| Equalizer | constellation and count | LS vs LMS / COMB / STA |

## v8 — what the receiver receives, and why

**What was missing compared with the guide.** The guide (week 2) measures *frames sent / triggers / frames decoded* while varying SNR, `threshold`, `min_plateau` and payload; the checklists of weeks 1–4 also ask for `c[n]`/`p[n]`, the received signal and the pre/post-equalizer constellations. v7 only had the constellation — without seeing the detection metric or the signal, no sweep can be explained.

**Added.**
- `sink_rx` — **RX - |received signal| (time)**: envelope of what comes out of the channel, window of 8192 samples (410 µs = one whole frame). One can read the silence (~0.15 of noise), the frame (~1.0) and, attached to the frame, the tags `packet_len`, `psdu_len` and `encoding`. `Ruido` and `Ganho RX` change the amplitude visibly.
- `sink_c` — **c[n] - normalised correlation** (Figure 2): plateau at 0.75 during the STS, noise at ~0.1, dashed line at the threshold. This is the reading that justifies `threshold ≤ 0.75`.
- Constellation **with markers (circles) and autoscale** instead of a continuous line: BPSK = two clusters at I = ±1 (with thickness = noise); QPSK = four, at ±0.7; 16-QAM = sixteen. `MCS` changes it immediately.
- `payload_len` on the panel (10–100 B) — the guide's payload sweep, limited to what this chain decodes: above ~140 B, gr-ieee802-11's `chunks_to_symbols` aborts with `Buffer too small for min_noutput_items`. It is the same wall the guide hits later (22 frames at 400 B, 0 at 600 B); here it appears earlier because the chain has an extra `pad` + `throttle`.
- **`throttle` at `samp_rate`** (20 Msps): without hardware the flowgraph ran as fast as possible and the window became "not responding". It is the warning `grcc` was already giving.

**Why BPSK is a line (and is not wrong).** BPSK has two symbols: +1 and −1 on the I axis, Q = 0. A "line" of points is the correct result; with autoscale the thickness (= noise) is visible. To see points in 2D, choose QPSK or QAM in the `MCS` selector — on the left of the panel.

**SNR in dB, without an instrument.** The TX signal has amplitude 1 and the noise is Gaussian with standard deviation `noise`, so SNR ≈ 20·log10(1/noise). The correspondence was verified against the `snr` field that `decode_mac` puts in the messages: `noise = 0.05` → predicted 26.0 dB, measured 26.4–27.6 dB. Quick table: 0.05 → 26 dB · 0.10 → 20 dB · 0.30 → 10 dB · 0.60 → 4 dB. This is the x-axis of the guide's tables.

**Console.** `decode` and `parse` no longer print their own log (`log: False`); only `msg_dbg` remains, with one `VERBOSE PDU DEBUG PRINT` block per frame — that is where `snr` and `frequency offset` are read, and where counting is done (`grep -c 'pdu length'`).

**Effect of each control (what to look at).**

| Control | Immediate effect |
|---|---|
| `MCS` | constellation 2 → 4 → 16 → 64 clusters; PDUs per second. Indices: 0 = BPSK 1/2, 1 = BPSK 3/4, 2 = QPSK 1/2, 3 = QPSK 3/4, 4 = 16-QAM 1/2 … |
| `Ruido` | thicker RX signal; c[n] with a shorter/lower plateau; more spread-out constellation; **above ~0.7 the frames disappear** (measured: 0.6 → 56 frames, 0.8 → 0). Range 0 to 1.0 so that the cliff can be crossed |
| `Ganho RX` | amplitude of the RX signal; the constellation and c[n] do **not** change (normalised detector) |
| `CFO` | the constellation rotates and closes into a circle when the residual CFO exceeds what the pilot corrects |
| `Threshold` | above 0.75 (ceiling = N_win/(N_win+16)) c[n] never triggers and the constellation empties |
| `Equalizador` | LS/LMS/COMB/STA — changes the spread of the clusters |
| `Payload (B)` | longer frames at the RX (`psdu_len` in the tags and in the pcap); 10–100 B decode, above ~140 B the chain aborts (see above) |

**Frame counting.** GR 3.10 has no counter block with output to the panel (and no `epy_block` in this installation); counting is done from the `pdu length` lines on the console (`python3 -u master.py`) or from the number of packets in `cdig_80211a.pcap`.

---

## v9 — verified matrix (measured, not estimated)

Everything below was measured on this chain (AWGN channel + the flowgraph's own multipath, `noise` as a variable), 8 s per point — hence ±2 frames of statistical noise. Counting by `grep -c 'pdu length'`.

**MCS (`encoding` 0–7), `noise` = 0.05, 8 s:**

| `encoding` | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| MCS | BPSK 1/2 | BPSK 3/4 | QPSK 1/2 | QPSK 3/4 | 16-QAM 1/2 | 16-QAM 3/4 | 64-QAM 2/3 | 64-QAM 3/4 |
| frames | 37 | 58 | 58 | 57 | 58 | 58 | 58 | 56 |

All eight decode — what changes is the constellation (2, 4, 16, 64 clusters). The 37 of MCS 0 is the start-up (the first frame comes out ~1.5 s later).

**Noise → measured SNR → frames (BPSK 1/2):**

| `noise` | 0.05 | 0.10 | 0.20 | 0.30 | 0.50 | 0.60 | 0.80 |
|---|---|---|---|---|---|---|---|
| `snr` of the message | 26.4 dB | 20.4 | 14.5 | 11.0 | 6.9 | 5.6 | — |
| frames / 8 s | 57 | 63 | 59 | 53 | 56 | 56 | **0–3** |
| 20·log10(1/noise) | 26.0 | 20.0 | 14.0 | 10.5 | 6.0 | 4.4 | 1.9 |

The receiver's `snr` follows the 20·log10(1/noise) estimate within ~1 dB. The cliff is between 0.6 and 0.8 (≈ 5 → 2 dB): BPSK 1/2 holds down to ~5 dB; at 0.8, 0 to 3 frames come out (edge) and the constellation becomes a random cloud. Zero frames, consistently, above 0.8.

**Equalizer (`algo`) at QPSK 1/2:** LS 59 · LMS 59 · COMB 59 · STA 62 frames. The algorithm changes the **spread** of the clusters, not the number of frames in this quasi-static channel.

**RX gain:** 1.0 → 26.4 dB/57 · 0.5 → 20.4 dB/57 · 0.1 → 6.9 dB/57 · 0.02 → **0**. Reducing the amplitude also lowers the SNR: it is the second path to the cliff (the first is the noise).

## v10 — real recordings instead of simulation

**Why.** The work has to run on the *readings* (`Wifi_Project_Baseband_recordings.zip`): 3 captures of 20 MHz, IQ `complex64` (interleaved float32 I,Q), no header. Simulating the transmitter no longer made sense — the receiver became the protagonist.

**What changed.**
- Input: `rx_src` (`blocks_file_source`, complex64, `repeat: True`) pointed to by the variable `input_file`; `offset`/`length` in samples to sweep long recordings.
- `gain_rx` (`multiply_const`) applies the **RX gain** — the recorded signal comes with amplitude ~10⁻³, so the default value is 100.
- The whole TX chain was removed (17 blocks: `msg_strobe`, `mac`, `mapper`, `hdr_gen`, `c2s_*`, `tsmux`, `alloc`, `ifft`, `cp`, `pad`, `gain_block`, `channel`) along with the controls that only made sense in simulation (`noise`, `MCS`, `payload`, `CFO`, `algo`).
- The three required parameters became **S&C window (N_win)**, **Threshold** and **RX gain**.

**What is real time and what is not (measured, not assumed).** GRC generates `set_<variable>` that only changes the variable; a block is only updated if its `.block.yml` declares `callbacks`. I checked both cases:
- `gain_rx` (`blocks_multiply_const_xx`) has `set_k(...)` → the gain changes **while running**.
- `moving_average` (window) and `sync_short` (threshold) have no setter at all (`dir()` only shows the methods of `gr::block`) and the C++ of gr-ieee802-11 does not expose `set_threshold` → they change with **Stop → Run**.

**pcap: it was empty and was fixed.** `foo_wireshark_connector` was fed by `parse_mac`, which delivers the Ethernet *payload* (without the 802.11 header) — it only wrote the 24 B header. It is now fed by `decode_mac` (PSDU with DLT 127) and it validates: 48 PDUs → **48 packets** in the file, `wlan.fc.type_subtype == 0x001d` (ACKs), read with `tshark`.

**Installation on a new machine.** `setup.ps1` / `setup.sh`: finds conda (or downloads radioconda), ensures `gnuradio=3.10` + `gnuradio-ieee802_11` + `gnuradio-foo`, extracts the recordings if it finds the zip, cuts the 12 MB clip and points `input_file`. It is idempotent (with everything installed it does nothing).

**Measured results.** 12 MB clip in a loop → **93 frames / 15 s**; `Sample2` (channel 6) → 90 / 20 s; `Sample1` (channel 36) → 107 / 25 s. SNR reported by `decode_mac`: **8.8 – 12.7 dB**. A 12 MB clip only works from sample 3e6 (the first 12 MB have no decodable frames) — that is why the included clip starts there.

## v11 — review against the paper, numerical guard and frictionless start

**Metric check.** Sample-by-sample recomputation of Schmidl & Cox eq. (1)–(3) over the clip, with the same parameters as the flowgraph: theoretical ceiling `N_win/(N_win+16) = 0.75`, measured **p99 = 0.72**, median **0.10**. The chain agrees with the paper (the table and the three deliberate differences are in `README_MASTER.md`).

**Division guard.** In silence `p → 0` and `|a|/p` blew up (`Inf`/`NaN`, going off the plot axis). `p_eps` (+1e-9) was added before the divider: `c ≤ 1` is guaranteed and `c[n]` no longer has spikes in silence.

**Useful threshold range, measured on the clip (12 s per point):** 0.30 → 0 frames · 0.40 → 51 · **0.56 → 70** · 0.80 → 0. Below ~0.35 the noise is above the threshold and the detector never sees a rise; above ~0.72 there is never a plateau.

**Out of the box.** `run.ps1`/`run.sh` now look for `grcc`/`python` (radioconda, miniconda or PATH) instead of assuming a path, run with `-u` and fail with a message that says what to do. `input_file` and the pcap keep an absolute path because the GRC evaluator has no `__file__` — `setup` rewrites the path on each machine.

## v12 — canvas simplification, Pluto input and week 7

**Simpler canvas.** The 30 loose notes (one per block, in a separate column) were replaced by **6 consolidated notes** next to the flowgraph: input, metric (eq. 1–3), synchronisation, output, controls and constellation. Same information grouped by stage; the `.grc` goes from 68 to 44 blocks and reads from top to bottom.

**Pluto input.** `tools/make_pluto.py` generates `master_pluto.grc` from `master.grc`, swapping only the source: `iio_pluto_source` (fc32, 20 Msps, `frequency`/`samplerate` with *callbacks*), no `throttle` (the hardware sets the rate) and `RX gain` at 1 (the Pluto has its own AGC). The same generator produces the week 7 demo. The two versions cannot diverge because they come from the same file.

**Week 7.** `Semana_07/README_Semana07.md` (connection, gains, USB, recording over the air, pitfalls) + `Semana_07/demo_s7_pluto_deteccao.grc` (Pluto → `|rx|` + `c[n]`, 24 blocks).

Verified: `grcc` rc = 0 on the three flowgraphs, 60–70 frames in 12 s on the clip, pcap with the same number of packets. Running on the Pluto was not tested on hardware.

## v13 — clean folder, readings in place and canvas layout

**Layout fixed.** The master had **3 pairs of blocks with the same coordinates** (`rx_src`/`mult`, `ma_c`/`sink_rx`, `samp_rate`/`input_file`) — left over from previous rewrites, they were stacked in GRC. The coordinates are now computed from the connection graph: 18 columns from left to right (one per level), variables in a column on the left and the 6 notes on the right. Zero repeated coordinates.

**Readings in the folder.** `Master/recordings/` now has the three full recordings (3.6 GB) besides the clip, and a `README.md` with channel/`freq`/duration. A new `.gitignore` excludes `Master/recordings/*.bin` (except the clip) — the recordings stay on disk, the repository does not grow.

**Clean folder.** Removed: the generated `.py` of weeks 1 and 2 (they are regenerated with `grcc`), the 743 MB zip of the recordings (extracted and deleted after being checked) and the old folder with the same name as the repository (initial experiments moved to `arquivo/experiencias_iniciais/`).

**Measured on the three full recordings (15 s):** Sample1 (channel 36) 837 frames · Sample2 (channel 6) 65 · Sample3 (channel 100) 1109 · clip in a loop 77–82. No exceptions.

**`make_pluto.py` rewritten** (the previous one lost the port numbers and the `options:` header): it now preserves the original connection lines and generates `master_pluto.grc` and the week 7 demo — both with `grcc` rc = 0. In a second review the leftovers of the rewrite were removed: the function `conns_of()` (replaced by `conn_lines()`), the dead assignments `notas = []`/`pares2 = []` and the fixed coordinate of the Pluto block (it now inherits the position of the `rx_src` it replaces, so that the master layout rules). The demo lost two variables nobody used (`bw`, `min_plateau`): 24 → 22 blocks.

**Wiki in English.** `Semana_07/week7/week7.md` — the week 7 page in the **same format as `week1`** (which is the only wiki page already published): title `# Week 7: ...`, numbered sections 1 Objectives / 2 Background used / 3 Work done / 4 Results / 5 Effect of the threshold / 6 Limitations observed / 7 Files / 8 Next steps, bundle `week7/` with `files/` (the three copies: `master_pluto.grc`, `demo_s7_pluto_deteccao.grc`, `make_pluto.py` — removed in v14, see below) and a `[Add here ...]` marker where the hardware captures are missing, as in week1. The `|rx|` inside table cells were escaped (`\|rx\|`) in the three READMEs, otherwise the table breaks on GitHub; outside tables they are not escaped, otherwise the backslash appeared.

## v14 — a single master: readings and Pluto, no copies

**Request.** Week 7 brought a second folder, `Semana_07/week7/files/`, with a `master_pluto.grc`, a `make_pluto.py` and a demo copied by hand — three duplicates of files that already exist in `Master/`, and already diverging from each other (the copy of the demo had 11,541 B against 12,136 B of the real one). There was also `Semana_07/master.py`, the Python that an accidental `grcc` generated into the week's folder.

**Done.** `Semana_07/week7/files/` deleted; `Semana_07/master.py` deleted and ignored in `.gitignore`. There is **one** master, `Master/master.grc`, and **one** Pluto version generated from it, `Master/master_pluto.grc`, plus the demo `Semana_07/demo_s7_pluto_deteccao.grc`. `make_pluto.py` writes exactly those two `.grc` and nothing else.

**Docs.** `week7.md` §7 now points to the repository paths (no longer mentions `files/`); a new §3.4 describes the demo and what it shows. `README_Semana07.md` §3 gains the list of what to observe in the demo — and corrects the idea of a `threshold` line drawn on the plot: the `qtgui_time_sink_x` have a single port, the threshold is compared by hand with the plateaus.

## v15 — week 7 aligned with the guide: decoding the payload

**Course correction.** The course guide (80211aRxGuide) defines **Week 7** as *work through decoding the payload* (section 2.8): blocks inside `OFDM Decode MAC`, how many symbols are demodulated at a time, de-interleaving, de-scrambling and recovery of the seed. The previous version of this folder treated the week as "putting the receiver on air with the Pluto", which in the guide is Week 8 material. The Pluto becomes an appendix.

**New demo.** `Semana_07/demo_s7_decode_payload.grc` (53 blocks, 39 connections), in the simulation format of weeks 5/6: `mac_tx` → `mapper` → `ifft` → `cp` → channel with noise, and the complete receiver up to `decode`, with `msg_dbg` and `pcap`. Four notes on the canvas: demodulation, de-interleaving, descrambling and FCS. It runs headless and decodes 78–83 frames in 10 s.

**Measured numbers** (`payload_len = 10`, PSDU 38 B, 10 s per point): `n_sym` = 14 (BPSK 1/2), 7 (QPSK 1/2), 5 (QPSK 3/4), 4 (16QAM 1/2), 2 (64QAM 2/3) — equal to `ceil((16+8·38+6)/n_dbps)`. Noise sweep: 81/83/81/80/44/4/0 frames for `noise` 0.05→0.90, without a single frame with an invalid FCS at any point.

**Docs.** `README_Semana07.md` rewritten for the guide's subject (questions answered, the five stages read from `lib/decode_mac.cc`, permutations computed, table of measurements) and the Pluto condensed into an appendix (§10). `week7/week7.md` rewritten with the same material in English, in the week1 format. A factual correction is recorded: `decode_mac` unpacks **hard decisions** (`!!(byte & 1<<k)`), so the "soft bits" attributed to the equalizer in week 5 do not exist in this receiver.

## v16 — FIR instead of moving averages, and the demo no longer freezes

**Request.** (i) The program stopped responding; (ii) the paper uses a **FIR**, not a moving average.

**Freezing.** It could not be reproduced without a GUI: the headless runs of the demo finish normally (83–84 frames in 10 s, zero exceptions). What was done, after learning that it happens **in GNU Radio Companion when moving the sliders/chooser and on Stop/Run**: the 12 `variable_qtgui_*` parameters of the demo became plain `variable`s. A widget applies the change live by calling setters of the running blocks — `set_noise_voltage` (`channel_model`), `set_algorithm` (`frame_equalizer`), `set_taps` (FIR) — and each one takes the *mutex* of the block that the flowgraph thread is holding: the window waits and Windows shows "not responding". There is also a `blocks_throttle2` at `samp_rate` after the channel, so the flowgraph never runs above the 802.11a/g rate (54 blocks, 40 connections; 83–85 frames in 10 s).

The **master** blocked for the same reason, with an aggravating factor: `nwin` was a slider and now feeds the FIR taps, i.e. every movement called `set_taps` on a 48-tap filter with 20 Msps running. `nwin` and `threshold` became construction variables (edit + Stop → Run, as already documented); `RX gain` stays a slider, as it is the only control with a cheap callback (`multiply_const::set_k`). `master_pluto.grc` and the Pluto demo are regenerated from the master and stay identical. Clip: 74–75 frames in 15 s, no exceptions. It is recorded that `channel_model` is **not** a continuous source — it only adds noise to the samples it receives — so between frames the chain is idle and the `throttle` does not change the frame count (81 before, 83–84 after). The cause of the blocking remains unconfirmed.

**FIR.** In `master.grc`, `ma_c` and `ma_p` were replaced by `fir_c` (`filter.fir_filter_ccf`, `nwin*[1.0/nwin]`) and `fir_p` (`filter.fir_filter_fff`, `(nwin+16)*[1.0/(nwin+16)]`) — the block of the paper's flowgraph. Propagated to `master_pluto.grc` (generated), to `make_pluto.py` (`DEMO_BLOCKS`) and to the week 7 demo. `master.py` was regenerated.

**It is equivalent.** At 5 Msps, where neither version is CPU-limited, the counts are bit-identical: clip 63 vs 63 frames in 20 s (SNR 9.89823 vs 9.89881 dB), channel 6 28 vs 28 (8.75228 dB in both).

**It costs throughput.** At 20 Msps the chain processes ~77 % of the samples it processed before (clip: 77→59 frames in 12 s, 188→145 in 24 s). On the three recordings, 15 s: 837→**635** (channel 36), 65→**35** (channel 6), 1109→**767** (channel 100); clip 77–82→**74**. The tables of `README_MASTER.md` were redone and the effect explained there.

## v17 — erratum of the metric ($c\to1$, not $0.75$) and demo constellation

**The error.** Entries v1, v2, v7/v8 and v11 explain the plateau of $c[n]$ as $N_{win}/(N_{win}+16)=0.75$ and use it to justify the failure of `threshold ≥ 0.78`. That is wrong: the two sums are **averages** (taps `1/N`) and, for the STS (constant modulus, periodic with period 16), $\lvert a\rvert\to A$ and $p\to A$ — **$c\to1$**, the Cauchy–Schwarz maximum. The 0.75 compares a sum of 48 samples with an average of 64, which neither FIR does; the "verification" of v11 (p99 0.72) was a recomputation script with sums, not the flowgraph.

**Measured on the flowgraph itself** (`file_sink` at the output of `c[n]`): synthetic demo p99 **0.997** (max 1.009); clip in the master p99 **0.915**, p95 0.53, median 0.13, max **1.022** — the excess over 1 comes from the 64-sample window being misaligned by 8 samples from the 48-sample one.

**Consequence for the `threshold`** (clip, 15 s per point): 0.56 → 75 frames · 0.70 → 67 · 0.80 → 73 · 0.90 → 82. Above 0.75 it **detects**; what limits is the noise reaching the threshold (~0.35) and the real plateau of the clip (~0.9).

**Week 7 demo constellation.** It appeared as a stroke at Q≈0 because the `qtgui_const_sink_x` was in *Line 1 Style = Dots* with *Marker = None*: it joined each +1 symbol to the next −1 with a dotted line. It now uses markers (circles) and no line, as in the master — now the two clusters at I = ±1 are visible.

## v18 — a single master with the three sources, counter on the panel and window close

**Status.** A single `master.grc`, now with the simulated TX chain **and** the three source groups
(simulated / file / Pluto) connected to the same `throttle`: switch with `D`/`E` in GRC, without
rewiring. `N_win`, `threshold` and `gain` are sliders again; contrary to what
v16 feared, the callbacks do not block: measured with the flowgraph running, `set_taps` (on the two
FIRs), `set_k` (on `c_escala`) and `set_noise_voltage` take 0.00 s each, and the complete `stop()`
takes 0.05 s.

**New block `rx_stats`.** `epy_block` with a 10 s sliding window: counts the
`wifi_start` tags at the output of `sync_short` and the `decode` messages with FCS ok, and publishes detected,
decoded, PDR and frames/s on a `qtgui_number_sink` — the panel that v16 declared
impossible ("GR 3.10.12 does not ship `epy_block`"). The sink got `autoscale`: in 10 s channel
36 and channel 100 go above 100 frames and the fixed axis saturated.

**Window close.** The `qt_gui` template of GRC 3.10.12 generates a `main()` that ends in
`qapp.exec_()` and does **not** call `stop()`/`wait()` — and the available snippet sections
(`main_after_init`, `main_after_start`, `main_after_stop`, `init_before_blocks`) have nothing
equivalent to "after exec". The `snippet` `fecho_seguro` of v13 existed but was never
invoked; it is now connected to the window's *Close* event and to `aboutToQuit`, hides the
window, runs `stop`/`wait` in a thread and ends the process. If `stop` does not finish in 3 s,
`faulthandler` writes the stack to `fecho_encravado.txt` and kills the process, so that GRC's `Run`
never stays stuck.

**Defaults.** `input_file` at `recordings/clip_ch6_20msps.bin` (12 MB, the one that travels in the repo) with
`rx_src` in `repeat: True`: the file group starts with one *Run*. Before it pointed to `Sample3`
(544 MB, outside git).

**Canvas note.** The formula $N_{win}/(N_{win}+16)$ came back with the rebuild of the master;
replaced by the v17 erratum (on the STS $c\to1$; on the clip p99 0.92 is measured).

## v19 — capture readable in Wireshark and close without messages

**What was wrong with the capture.** The `pcap` opened, but the frames came out with the raw test payload
(`0x41`): without an LLC/SNAP header Wireshark read the first bytes as LLC and showed
`DSAP 0x40 Group, SSAP 0x40 Response` instead of `SNAP`. `msg_strobe` now prefixes
`AA AA 03 00 00 00 88 B5` (OUI `00:00:00`, experimental EtherType `0x88b5`): the PSDU grows by 8 B
(24 + 8 + `payload_len`, 42 B with the default 10) and `tshark` shows `wlan → llc → snap` with
`PID 0x88B5`. The filter `wlan.fc.type_subtype == 0x20` (*Data*) still applies.

**File path.** `master.py` prints at start-up `pcap: <absolute path>`; the
`file_sink` writes to the working directory and without this one did not know which file to open.

**Close.** `faulthandler`/`fecho_encravado.txt` were removed (it could fail to create the file and
left an exit code of 1) along with the error `print`: *Close* hides the window, does `stop`/`wait`
in a thread and ends with `os._exit(0)`; a 2 s `Timer` guarantees the exit even if `stop` hangs.
Verified in `offscreen`: closes in ~3 s with code 0, no traceback and no diagnostic file.

**Clean-up.** Removed from the `Master/` folder: `tools/make_pluto.py` (it generated the Pluto `.grc`, which
no longer exist), `master_pluto.grc`/`master_file_source.grc`/`master_simulated.grc` and the
`master_ficheiro.py` generated from them, `.t/` (empty folders from the GRC dialog), `__pycache__/` and
`cdig_80211a.pcap` (a result, recreated at each run). What remains: `master.grc` (source),
`master.py` + `master_rx_stats.py` (generated), `README`/`CHANGELOG`, `run.*`/`setup.*`,
`tools/point_input.py`, `wireshark_live.py` (optional) and `recordings/`.

## v20 — out of the box: explicit source, fixed paths and `rx_stats` revised

**Readable start-up.** `master.py` prints three lines before starting: `entrada (ficheiro):`
(the absolute path of the clip and a warning if it does not exist), `fonte:` (simulated / file / Pluto,
detected with `hasattr` — GRC does not instantiate the blocks of disabled groups) and `pcap:` (the
file Wireshark should open). And it changes to its own folder at start-up (snippet
`entrada`, section `init_before_blocks`), so the relative paths of `input_file` and of the
pcap always resolve to the same place, wherever `Run` comes from.

**Gain of the file group.** `gain_rx` now applies `100 × gain`: the clip comes with amplitude
~10⁻³ and with the slider at 1 (the simulated value) `|rx|` stayed stuck at zero. Now the same
slider serves both groups without touching it — 1 → 1 in the simulated group, 1 → 100 in the file group.

**`tools/point_input.py`.** Stores a **relative** path for files inside `Master/` (the
`.grc` is no longer tied to the machine) and rewrites nothing when `input_file` already points to the
same place; `setup` can call it freely.

**`rx_stats` revised.** `time.monotonic()` instead of `time.time()` (the system clock can
jump), rate divided by the time **actually elapsed** (it does not wait 10 s for the window to fill),
configurable `tag_key` (no longer tied to `wifi_start`) and a docstring saying that the
samples only serve as a clock.

Verified (all in `offscreen`, lighter than with the windows open — these numbers are not
comparable with the 15 s table in the README): `grcc` rc = 0; simulated source 12 frames in 8 s (the
`interval` of 500 ms gives 2 frames/s); file source, in a temporary variant with the groups
swapped, 81 frames in 10 s and a 3507 B pcap; a run from another folder writes the pcap in
`Master/`; `point_input.py` idempotent.

## v21 — Pluto by default, `pcap_stats` and the documentation aligned with the `.grc`

This entry describes the `master.grc` committed on 4 December 2026, which changed after v20, and brings the
README and the canvas notes back into line with it.

**Sources.** Two groups instead of three: **Pluto** (`pluto`, enabled by default, `uri = pluto_uri`,
`slow_attack` AGC) and **file** (`rx_src` + `gain_rx`, disabled). The simulated group (13 blocks, internal
802.11a TX) was removed. The title of the flowgraph is now "Master - recetor 802.11a/g/p (fonte: ficheiro / Pluto)".

**Outputs.** `decode` → `pcap_stats` only. The Parse MAC, the Socket PDU on TCP 52001, the Message Debug,
the gr-foo Wireshark Connector + File Sink and the `rx_stats` block + QT Number Sink were removed.

**New custom block `pcap_stats`** (`epy_block`, extracted to `master_pcap_stats.py`). Message input `in`
from `decode`. It writes `cdig_80211a.pcap` with a **radiotap** header (link type 127; fixed fields: rate 6 Mb/s,
channel 178, signal +10 dBm) and opens a statistics window (frames/s, SNR, CFO, PSDU throughput, bars per
frame type, last frame, totals), refreshed every 0.5 s. `master_rx_stats.py` stays in the folder but is no
longer used by the `.grc`.

**Taps of the S&C filters.** `fir_c` and `fir_p` now have taps `[1.0]*nwin` and `[1.0]*(nwin+16)` (**sums**),
not `1/N`. With sums, the plateau of $c[n]$ on the STS is $N_{win}/(N_{win}+16)$ = 0.75 for $N_{win}=48$,
not 1. This reverses the v17 erratum for this version: the erratum was right for taps `1/N`, but those are
no longer the taps of the `.grc`. The threshold sweep of v11 and the measurements of v16–v20 were taken
with taps `1/N` and were not repeated.

**Window close.** `fecho_seguro` now calls `os._exit(0)` right after starting `stop`/`wait` in a thread,
so the window closes at once; the 5 s safety timer written after that call is never reached.

**Panel.** Besides `nwin`, `threshold` and `gain`, the panel has `eq_algo` (Equalizador: LS / LMS / COMB /
STA), `escala_rx` (Y scale of the RX plot) and `pluto_gain` (no effect while the AGC is selected). The plots
are `sink_rx`, `spectrum` (Espetro RX), `sink_c` and `const_post`.

**Documentation.** `README_MASTER.md` rewritten for this version (two sources, `pcap_stats`, ceiling
$N_{win}/(N_{win}+16)$, Pluto in the limitations). Canvas notes `nota_entrada`, `nota_fonte`,
`rotulo_fontes`, `nota_sc` and `nota_out` and the label of the `gain` slider updated to match the blocks.

## Technical debt and next steps (W7+)

| Item | Impact | Effort |
|---|---|---|
| ~~Guard on the division of $c[n]$ ($p<\epsilon$)~~ | solved in v11 with `p_eps` (+1e-9) | — |
| ~~`N_win` applicable live~~ | solved in v18: slider with live `set_taps`, 0.00 s of blocking measured | — |
| Radiotap in the pcap | done in v21 (`pcap_stats`), but with fixed fields; fill rate, channel and signal from the frame metadata | low |
| `decode_mac` split into blocks (deinterleaver, Viterbi, descrambler) | real experimentation with algorithms | high (C++/GRC) |
| Resampling/AGC in the receive chain | robustness with the Pluto | medium |

## Repository version history

```
v1  Schmidl & Cox chain + simulated TX/RX (W1)
v2  sync_short + tags + threshold/gain sliders (W2)
v3  sync_long + delay + LTS probe + injected CFO (W3)
v4  FFT + equalizer + constellations + MCS/algorithm (W4)
v5  decode_mac + metadata + pcap (W5)
v6  parse_mac + Socket PDU 52001 + full panel (W6)
v7  final simplification: post-equalizer constellation + 6 parameters
v8  received signal envelope + c[n] + constellation with markers + payload 10-100 B + throttle
v9  noise 0-1.0 (crosses the cliff) + measured SNR note + verified experiment matrix
v10 real recordings (file source) + Window/Threshold/Gain + pcap fixed + setup/run
v11 check against the paper + division guard in c[n] + useful threshold range + robust run
v12 simplified canvas (6 notes) + generated master_pluto.grc + week 7 (Pluto)
v13 layout without overlaps + full readings in the folder + clean-up + make_pluto fixed
v14 a single master (master.grc + generated master_pluto) and one demo; end of the copies in week 7
v15 week 7 = decoding the payload (new demo, n_sym and noise measurements); Pluto in an appendix
v16 FIR (fir_filter) instead of moving averages + throttle in the week 7 demo
v17 metric erratum (ceiling 1, not 0.75) + demo constellation with markers
v18 a single master with 3 sources (D/E), rx_stats block on the panel, safe window close
v19 pcap with LLC/SNAP (SNAP readable in Wireshark) + pcap path printed + close without messages
v20 out of the box (start-up banner, master folder, gain_rx x100) + rx_stats revised
v21 Pluto by default + file, pcap_stats (radiotap pcap + statistics window), summing FIR taps, docs aligned
```
