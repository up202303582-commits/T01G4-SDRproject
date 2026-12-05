# Master — 802.11a/g/p receiver with three sources (simulated, IQ file, Pluto)

OFDM 802.11a/g/p receiver in GNU Radio. It has **three sources connected to the same flowgraph** and starts
**out of the box** on the simulated source (internal 802.11a TX): no files, hardware or
transmitter needed, just `Run`. For real traffic, switch to the **file** group (IQ recorded at
20 Msps) or **Pluto**. In every case the receiver detects, equalizes, decodes, shows
three plots and writes a `.pcap`.

```
simulated: msg_strobe ─► mac ─► OFDM ─► channel ─┐
file:      rx_src ─► gain_rx ────────────────────┼─► throttle ─┬─► |rx| (time)
Pluto:     pluto ────────────────────────────────┘              ├─► c[n] (Schmidl & Cox)
                                                                │      └─► sync_short ─► sync_long ─► FFT ─► eq ─┬─► constellation
                                                                └──────────────────────────────────────────────┴─► decode ─► parse ─┬─► pcap
                                                                                                                                   └─► socket 52001
```

## Out-of-the-box start

`master.py` prints three lines at start-up:

```
entrada (ficheiro): C:\...\Master\recordings\clip_ch6_20msps.bin
fonte: simulado (TX interno)
pcap: C:\...\Master\cdig_80211a.pcap
```

The first says which file the **file** group would use (and warns if it does not exist), the second which
of the three sources is active, the third where Wireshark should open. `master.py` changes to its
own folder at start-up, so relative paths (`recordings/…`, the pcap) always resolve
to the same place — whether `Run` comes from GRC, from `run.ps1` or from `python Master/master.py`.

(The console lines are printed in Portuguese by the program: *entrada (ficheiro)* = input (file), *fonte* = source, *simulado (TX interno)* = simulated (internal TX).)

## Installation (new machine)

Windows:

```
powershell -ExecutionPolicy Bypass -File Master\setup.ps1
```

Linux/macOS:

```
bash Master/setup.sh
```

The script does everything: it finds `conda` (or downloads and installs **radioconda**), ensures
`gnuradio 3.10` + `gnuradio-ieee802_11` + `gnuradio-foo`, extracts the recordings if it finds
`Wifi_Project_Baseband_recordings*.zip` in Downloads, cuts a 12 MB clip into
`Master/recordings/` and makes sure `input_file` points there (with a **relative** path, so the
`.grc` is not tied to one machine). If everything is already installed, it does not
install anything — it can be run as many times as needed.

## Running

```
powershell -ExecutionPolicy Bypass -File Master\run.ps1      # Windows
bash Master/run.sh                                           # Linux/macOS
```

or open `master.grc` in GNU Radio Companion and press **Run**. The three plot windows
appear in the panel; the console prints, per frame, `snr` and `frequency offset`.

## The three required parameters

| Control | What it is | Effect | Applied |
|---|---|---|---|
| **S&C window (N_win)** | window of the FIR filters for `a[n]` and `p[n]` (eq. 1 and 2 of Schmidl & Cox) | 16 → jittery metric, detects noise; 48 (reference value) → clean plateau; 128 → slow metric, delays detection | **in real time** |
| **Threshold** | level of `c[n]` that opens the detection window (`min_plateau + 1` samples above) | low (0.3) → detects more, including false ones; high (0.9) → only strong STS get through; above the ceiling `N_win/(N_win+16)` it never triggers | **in real time** |
| **RX gain** | multiplies the recorded samples (here they have amplitude ~10⁻³); the block of the file group applies `100 × gain`, so the value 1 already gives a gain of 100 | only changes the scale of the signal: 1 → `\|rx\|` ≈ 1; 10 → saturates the plot; does not change decoding (the detector is normalised) | **in real time** |

All three are **live sliders**. Moving `N_win` rebuilds the taps of the two FIR filters (`set_taps`), moving the `threshold` calls `set_k` on `c_escala`, and the gain is a `multiply_const` (`set_k`); measured with the flowgraph running, each of these callbacks blocks its block for less than 0.01 s, so the GUI stays responsive. `sync_short` has no threshold *setter*: it stays at 0.5 and `c_escala` multiplies `c[n]` by `0.5/threshold`, which gives exactly `c[n] > threshold`. The only one with a cost is `N_win` (it rebuilds the FIR history): changing it with dense traffic shows briefly in the frame rate.

## Input: `input_file`

Block `input_file` (GRC variable). Format: **complex64, 20 Msps, no header**.

```
python Master/tools/point_input.py C:/dados/Sample1_20MHz_Channel36.bin
```

Recordings in `Master/recordings/` (3.6 GB — they stay on disk, they do **not** go into git, see `.gitignore`). The
12 MB clip is cut by `setup` from the recordings zip; without the clip, the **simulated** group still
starts (it is the one active by default):

| File | Channel | `freq` to set in the variable | Duration at 20 Msps |
|---|---|---|---|
| `clip_ch6_20msps.bin` (12 MB, default) | 6 (2.4 GHz) | 2437e6 | 0.075 s, looped |
| `Sample1_20MHz_Channel36.bin` | 36 (5 GHz) | 5180e6 | 10 s |
| `Sample2_20MHz_Channel6.bin` | 6 (2.4 GHz) | 2437e6 | 10 s |
| `Sample3_20MHz_Channel100.bin` | 100 (5 GHz) | 5500e6 | 3.5 s |

`freq` only feeds the metadata/radiotap of the pcap; it does not affect decoding. The
`rx_src` block has `offset` and `length` in **samples** (useful to sweep a long recording without
loading all of it) and `repeat: True`, so the 12 MB clip runs in a loop.

## Source: file **or** Pluto

There is **one** `master.grc` with three source groups, all already connected to the same
`throttle`: only one is active at a time, and switching is `D` (disable the current group) + `E` (enable the
desired one) in GRC, without rewiring.

| Group | Blocks | Source | When |
|---|---|---|---|
| **simulated** (active by default) | `msg_strobe` → `mac_tx` → `mapper` → OFDM → `channel` (13 blocks) | TX synthesised in GRC itself | starts on any machine, with no files or hardware |
| **file** | `rx_src` + `gain_rx` | `File Source` complex64, 20 Msps, `repeat: True` | real recordings |
| **Pluto** | `pluto` + `pluto_gain` | `PlutoSDR Source` fc32, 20 Msps | Pluto connected over USB/Ethernet |

With the **file** group, the `throttle` imposes 20 Msps of wall-clock time and `gain_rx`
multiplies the recorded samples (amplitude ~10⁻³, hence the value 100). With the **Pluto** group the
`throttle` is no longer the limit (the hardware sets the rate) and the digital gain goes to 1 — the
Pluto delivers full-scale samples and has its own AGC. The `master_pluto.grc` and
`tools/make_pluto.py` of v16 were removed: the Pluto source is inside the master. Details on
connection, gains and pitfalls: [`../Semana_07/README_Semana07.md`](../Semana_07/README_Semana07.md).

## Outputs

- **RX - |received signal|**: envelope of the signal; the tags `packet_len`/`psdu_len`/`encoding` appear attached to each frame.
- **c[n]**: normalised Schmidl & Cox metric, with the dashed line at the `threshold` value.
- **Post-equalizer constellation**: 48 data subcarriers per OFDM symbol.
- **`Master/cdig_80211a.pcap`**: open in Wireshark. `master.py` prints the
  absolute path of the file at start-up (`pcap: ...`), which is the one to open — the path is relative to the
  working directory. Filter: `wlan.fc.type_subtype == 0x20` (*Data*). The frames carry an
  LLC/SNAP header (OUI `00:00:00`, EtherType `0x88b5` for experimental use) and 10–100 B of
  test payload (`0x41`), so Wireshark shows `wlan → llc → snap`.
  No script is needed: the `file_sink` is *unbuffered*, so just open the file and
  do **View → Reload** (`Ctrl+R`) to see the frames that arrived since the last read. The
  `wireshark_live.py` only automates that *reload* (and warns when the flowgraph restarted and truncated the
  file); without it, reopen the pcap at each `Run`.
- **TCP socket `127.0.0.1:52001`**: raw PDUs; a client is needed (`nc 127.0.0.1 52001`).

## Custom block `rx_stats`

`epy_block` (Python inside the `.grc`; GRC extracts it to `Master/master_rx_stats.py`) that
turns tags and messages into the four numbers of the panel: **Detected** (`wifi_start` tags at the
output of `sync_short`), **Decoded** (messages from `decode` with FCS ok), **PDR** (%, in the
same window) and **Frames/s**. Its inputs are the `sync_short` stream (it serves as a clock and carries the tags) and
the `decoded` message; its outputs are four floats to the `stats_sink`.

| Parameter | Default | What it is |
|---|---|---|
| `janela_s` | `10.0` | length of the sliding window, in seconds |
| `decim` | `20000` | samples per `work` call (1 kHz at 20 Msps: negligible load) |
| `tag_key` | `wifi_start` | tag counted as a detection (works for any detector) |

Counting uses `time.monotonic()` and the rate divides by the time **actually elapsed**: after
2 s the number is already correct, it does not wait for the 10 s window to fill.

## Measured results (15 s of running, `Master/recordings/`)

| Input | Frames in 15 s (FIR) | Before (moving averages) |
|---|---|---|
| `clip_ch6_20msps.bin` (12 MB, looped) | 74 | 77–82 |
| `Sample1_20MHz_Channel36.bin` | **635** | 837 |
| `Sample2_20MHz_Channel6.bin` | **35** | 65 |
| `Sample3_20MHz_Channel100.bin` | **767** | 1109 |

The three full recordings run without a single exception; channel 6 is the weakest (sparse
traffic in the capture), channels 36 and 100 are dense traffic.

**Why the numbers went down.** Counting is done in wall-clock time: with the two FIR filters the chain processes ~77 % of the samples it processed with the moving averages (clip: 145 vs 188 frames in 24 s, 59 vs 77 in 12 s). Not a single detection is lost — at 5 Msps both versions count the same — speed is lost, and at 20 Msps the throttle is no longer the limit and the processing becomes it. On a Pluto in real time this means a smaller margin; lowering the `samplerate` to 10e6 recovers it (at the cost of the lag of 16 already documented).

Counting: the **RX Statistics** panel (block `rx_stats`, 10 s sliding window) shows
detected, decoded, PDR and frames/s every 0.5 s; for the total of a run,
`grep -c "pdu length"` on the console or the number of packets in the pcap.

## Check against the paper (Schmidl & Cox)

The chain implements eq. (1)–(3) of the paper with the 802.11 STS (period 16 samples = 0.8 µs at 20 Msps):

| Paper | In the flowgraph |
|---|---|
| $P(d)=\sum_{m=0}^{L-1} r^*(d+m)\,r(d+m+L)$ | `d16` + `conj` + `mult` (lag 16) + `fir_c` (FIR with `N_win` taps `1/N_win`) |
| $R(d)=\sum_{m=0}^{L-1}\lvert r(d+m+L)\rvert^2$ | `mag2` + `fir_p` (FIR with `N_win+16` taps `1/(N_win+16)`) |
| $M(d)=\lvert P(d)\rvert^2/R(d)^2$ | `mag_c` + `div` → $c[n]=\lvert a[n]\rvert/p[n]$ |
| plateau of $M(d)$ | `sync_short` with `threshold` + `min_plateau` |

**The paper's filter, not a moving average.** The two sliding sums are `filter.fir_filter_ccf` and `filter.fir_filter_fff` with rectangular taps (`nwin*[1.0/nwin]` and `(nwin+16)*[1.0/(nwin+16)]`), which is the block used in the paper's flowgraph. The maths is that of a moving average of `N` samples (same group delay, `(N-1)/2`): at 5 Msps, where neither version is limited by the CPU, the FIR and the moving average give exactly the same frames and the same SNR (clip 63/63 frames in 20 s, 9.8982 vs 9.8988 dB; channel 6 28/28, 8.75228 dB in both). What changes is the cost: two FIR filters with 48 and 64 taps per sample are ~25 % heavier than the O(1) sliding sum of `moving_average` (see “Measured results”).

**Why `N_win+16` in `p[n]`.** The product uses samples offset by 16, so the power window covers both ends: it guarantees $\lvert a\rvert\le\sqrt{P\,(d)P\,(d+16)}$ for the two `N_win` windows. It costs a misalignment of 8 samples between the two branches (the 48-tap FIR delays 23.5 samples, the 64-tap one delays 31.5).

**Ceiling: 1, not 0.75.** The two sums are **averages** (taps `1/N`), so for the STS — constant modulus and periodic with period 16 — $\lvert a\rvert\to A$ and $p\to A$: **$c\to1$**, which is the Cauchy–Schwarz maximum when the two 48-sample windows see the same signal. Earlier versions of this document said $N_{win}/(N_{win}+16)=0.75$; that compares a sum of 48 samples with an average of 64, and it is not what these two FIR filters do. Measured with a `file_sink` at the output of `c[n]`: synthetic demo **p99 = 0.997** (max 1.009), clip in the master **p99 = 0.915**, p95 0.53, median 0.13, max **1.022** — the slight excess comes from the 64-sample window being able to fall on less power at the frame edges.

**Useful range of the `threshold` (measured on the clip, 15 s each, 2026-12):**

| threshold | 0.30 | 0.40 | **0.56** | 0.70 | 0.80 | 0.90 |
|---|---|---|---|---|---|---|
| frames | 0 | 51 | **75** | 67 | 73 | 82 |

Above 0.75 it **detects** — what limits is the threshold falling below the noise (~0.35) and the real plateau of the clip (~0.9), not a ceiling at 0.75.

Below ~0.35 the `c[n]` of the noise is almost always above the threshold and the plateau detector never sees a rise; above ~0.72 there is never a plateau. **0.56 is the best measured point.**

**Deliberate differences from the paper:** (i) the paper uses $\lvert P\rvert^2/R^2$, here $\lvert P\rvert/R$ — a monotonic transformation, the threshold decision is the same; (ii) the paper looks for the maximum of the plateau, here threshold + `min_plateau` is used, which is what `gr-ieee802-11` offers; (iii) the fine CFO does not come from the phase between the two halves (paper), it comes from the 2 LTF (`sync_long`) and then from the 4 pilots (`frame_equalizer`) — more accurate in 802.11.

**Numerical guard.** In silence $p\to0$ and the division gave `Inf`/`NaN` (`c[n]` went off the axis). `p_eps` (+1e-9) was added before the divider: the plot no longer has `Inf`/`NaN` spikes (it does not guarantee $c\le1$ — at the frame edges 1.02 is measured, see "Ceiling").

## Custom blocks that would make sense (not implemented)

| Block | What for | Replaces | Effort |
|---|---|---|---|
| `sc_detector` | S&C metric with `set_window()`/`set_threshold()` **live**, output `c[n]` + detection tag | `d16`+`conj`+`mult`+`fir_c`+`mag_c`+`mag2`+`fir_p`+`div`+`sync_short` (9 blocks) | medium (Python, ~80 lines) |
| ~~`frame_counter`~~ | solved: it is `rx_stats` (section above) | — | — |
| `pcap_writer` | write the pcap without `gr-foo`, with a configurable name | `foo_wireshark_connector` | low/medium |
| `rx_source` | single source: file, list of files or SDR, with automatic scaling | `rx_src` + `gain_rx` | low |
| `snr_csv` | write `snr`, `encoding`, `freq offset` per frame to a CSV | nothing (the guide's tables are done by hand) | low |
| `csi_plot` | plot of $\lvert H(f)\rvert$ from the `csi` field of the messages | nothing | medium |

`sc_detector` is the only one that changes the guide's chain — the others are instrumentation around it.

## Known limitations

- The Pluto path of the demo/master was **compiled** (rc = 0) but not run on hardware on this machine; running with the Pluto has to be done with the device connected.

- **Closing the window.** The `main()` that GRC 3.10.12 generates for `qt_gui` ends in `qapp.exec_()`
  without `stop()`/`wait()`; closing the window left the process with the flowgraph threads alive
  (and GRC's *Run* stuck). The `snippet` `fecho_seguro` is connected to the window's *Close* event and
  to `aboutToQuit`: it hides the window, does `stop`/`wait` in a thread and exits with code 0; a
  2 s `Timer` guarantees the exit even if `stop` hangs, without writing files or messages.

- **Heavier S&C filter.** The two FIR filters (48 and 64 taps) cost ~25 % of throughput at 20 Msps on this machine; the metric is identical to that of a moving average.
- **Window and threshold only at start-up** (see above); the gain is real time.
- The constellation shows **real traffic**: a mix of BPSK/QPSK/QAM from several frames, so it is
  a cloud and not two or four clean points as in the simulation.
- `payload`/`MCS`/noise no longer exist as controls: they now come from the file.
- Recordings with `Sample3` (channel 100) may have less traffic; in that case adjust `offset`.

See `CHANGELOG_MASTER.md` for the history (v20 = this version).
