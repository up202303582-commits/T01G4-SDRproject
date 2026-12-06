# Master — 802.11a/g/p receiver with two sources (Pluto, IQ file)

OFDM 802.11a/g/p receiver in GNU Radio. It has **two sources connected to the same flowgraph**:
the **Pluto** (active by default) and an **IQ file** recorded at 20 Msps (disabled). Only one is
active at a time. In both cases the receiver detects, equalizes, decodes, shows four plots and
a statistics window, and writes a `.pcap` with a radiotap header.

```
Pluto:  pluto ─────────────────┐
file:   rx_src ─► gain_rx ─────┴─► throttle ─┬─► |rx| (time) and spectrum
                                             ├─► c[n] (Schmidl & Cox)
                                             │      └─► sync_short ─► sync_long ─► FFT ─► eq ─┬─► constellation
                                             └───────────────────────────────────────────────┴─► decode ─► pcap_stats ─┬─► pcap (radiotap)
                                                                                                                       └─► statistics window
```

## Start-up

`master.py` prints these lines at start-up:

```
entrada (ficheiro): C:\...\Master\recordings\clip_ch6_20msps.bin
pcap: C:\...\Master\cdig_80211a.pcap
fonte: Pluto
pcap: C:\...\Master\cdig_80211a.pcap
```

`entrada (ficheiro)` says which file the **file** group would use (and warns if it does not exist), `fonte` says which
of the two sources is active (`Pluto` or `ficheiro`), and `pcap` says which file Wireshark should open (it is
printed twice: once by the `pcap_stats` block and once by the `fecho_seguro` snippet). `master.py` changes to its
own folder at start-up, so relative paths (`recordings/…`, the pcap) always resolve
to the same place — whether `Run` comes from GRC, from `run.ps1` or from `python Master/master.py`.

(The console lines are printed in Portuguese by the program: *entrada (ficheiro)* = input (file), *fonte* = source, *ficheiro* = file.)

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

or open `master.grc` in GNU Radio Companion and press **Run**. The plots appear in the main window
and the statistics appear in a second window opened by `pcap_stats`.

With the Pluto group active (the default), the Pluto must be connected before `Run`: the block connects to the
device when the flowgraph starts. Without a Pluto, switch to the file group (see "Source: Pluto **or** file").

## The three required parameters

| Control | What it is | Effect | Applied |
|---|---|---|---|
| **S&C window (N_win)** | window of the FIR filters for `a[n]` and `p[n]` (eq. 1 and 2 of Schmidl & Cox) | 16 → jittery metric, detects noise; 48 (reference value) → clean plateau; 96 → slow metric, delays detection | **in real time** |
| **Threshold** | level of `c[n]` that opens the detection window (`min_plateau + 1` samples above) | low (0.3) → detects more, including false ones; high → only strong STS get through; above the ceiling `N_win/(N_win+16)` (0.75 for N_win = 48) it never triggers | **in real time** |
| **RX gain** | in the file group, multiplies the recorded samples (amplitude ~10⁻³); the block applies `100 × gain`, so the value 1 already gives a gain of 100 | only changes the scale of the signal: 1 → `\|rx\|` ≈ 1; 10 → saturates the plot; does not change decoding (the detector is normalised) | **in real time** |

All three are **live sliders**. Moving `N_win` rebuilds the taps of the two FIR filters (`set_taps`), moving the `threshold` calls `set_k` on `c_escala`, and the gain is a `multiply_const` (`set_k`); measured with the flowgraph running, each of these callbacks blocks its block for less than 0.01 s, so the GUI stays responsive. `sync_short` has no threshold *setter*: it stays at 0.5 and `c_escala` multiplies `c[n]` by `0.5/threshold`, which gives exactly `c[n] > threshold`. The only one with a cost is `N_win` (it rebuilds the FIR history): changing it with dense traffic shows briefly in the frame rate.

The panel also has **Equalizador** (LS / LMS / COMB / STA), **Escala Y do grafico RX** (Y scale of the RX plot) and **Ganho Pluto (dB)**. The Pluto gain slider has no effect in this version, because the Pluto block uses the `slow_attack` AGC.

## Input: `input_file`

Block `input_file` (GRC variable). Format: **complex64, 20 Msps, no header**.

```
python Master/tools/point_input.py C:/dados/Sample1_20MHz_Channel36.bin
```

Recordings in `Master/recordings/` (3.6 GB — they stay on disk, they do **not** go into git, see `.gitignore`). The
12 MB clip is cut by `setup` from the recordings zip:

| File | Channel | `freq` to set in the variable | Duration at 20 Msps |
|---|---|---|---|
| `clip_ch6_20msps.bin` (12 MB, default) | 6 (2.4 GHz) | 2437e6 | 0.075 s, looped |
| `Sample1_20MHz_Channel36.bin` | 36 (5 GHz) | 5180e6 | 10 s |
| `Sample2_20MHz_Channel6.bin` | 6 (2.4 GHz) | 2437e6 | 10 s |
| `Sample3_20MHz_Channel100.bin` | 100 (5 GHz) | 5500e6 | 3.5 s |

With the file group, `freq` only feeds the equalizer metadata; it does not affect decoding (the radiotap
header of the pcap has a fixed channel field, see "Outputs"). The `rx_src` block has `offset` and `length` in
**samples** (useful to sweep a long recording without loading all of it) and `repeat: True`, so the 12 MB
clip runs in a loop.

## Source: Pluto **or** file

There is **one** `master.grc` with two source groups, both already connected to the same
`throttle`: only one is active at a time, and switching is `D` (disable the current group) + `E` (enable the
desired one) in GRC, without rewiring.

| Group | Blocks | Source | When |
|---|---|---|---|
| **Pluto** (active by default) | `pluto` | `PlutoSDR Source` fc32, 20 Msps, `uri = pluto_uri` (`ip:192.168.2.1`; empty = USB) | Pluto connected over Ethernet/USB |
| **file** | `rx_src` + `gain_rx` | `File Source` complex64, 20 Msps, `repeat: True` | real recordings, no hardware |

With the **file** group, the `throttle` imposes 20 Msps of wall-clock time and `gain_rx`
multiplies the recorded samples (amplitude ~10⁻³, hence the value 100). With the **Pluto** group the
`throttle` is no longer the limit (the hardware sets the rate) and the Pluto delivers full-scale samples with its
own AGC (`slow_attack`); the canvas note says that 40 dB of manual gain gave 8 times fewer frames than the AGC. The
connection can be tested with `iio_info -u ip:192.168.2.1`.

The simulated group (internal 802.11a TX) of v18–v20 is not part of this version (see `CHANGELOG_MASTER.md`, v21).

## Outputs

- **RX - |received signal|**: envelope of the signal.
- **Spectrum RX**: spectrum of the received signal (2048-point FFT).
- **c[n]**: normalised Schmidl & Cox metric.
- **Post-equalizer constellation**: 48 data subcarriers per OFDM symbol.
- **Statistics window** (`pcap_stats`): frames per second, SNR, CFO and PSDU throughput, a bar chart per frame type, the last frame received and the totals.
- **`Master/cdig_80211a.pcap`**: open in Wireshark. `pcap_stats` writes it with a **radiotap** header (link type 127), so
  Wireshark shows `radiotap → wlan`. The radiotap fields are fixed (rate 6 Mb/s, channel 178, signal +10 dBm): they are
  placeholders, not measurements. Filter: `wlan.fc.type_subtype == 0x20` (*Data*).
  No script is needed: the file is written *unbuffered*, so just open it and
  do **View → Reload** (`Ctrl+R`) to see the frames that arrived since the last read. The
  `wireshark_live.py` only automates that *reload* (and warns when the flowgraph restarted and truncated the
  file); without it, reopen the pcap at each `Run`.

There is no Parse MAC, Socket PDU or Message Debug block in this version: `pcap_stats` is the only consumer of the decoded frames.

## Custom block `pcap_stats`

`epy_block` (Python inside the `.grc`; GRC extracts it to `Master/master_pcap_stats.py`). It has one message input,
`in`, connected to the `out` port of `decode`, and no stream inputs or outputs. For each decoded frame it:

1. writes a pcap record (radiotap header + MPDU) to `cdig_80211a.pcap`;
2. reads `snr` and `frequency offset` from the message metadata, and the type, transmitter and receiver from the MAC header;
3. updates the counters that the statistics window shows every 0.5 s.

The window is not opened if the environment variable `ESTAT_SEM_JANELA` is set (useful for runs without a screen).
It replaces the gr-foo Wireshark Connector + File Sink and the older `rx_stats` block + QT Number Sink of v18–v20
(`Master/master_rx_stats.py` is the extracted code of that older block and is no longer used by the `.grc`).

## Measured results (15 s of running, `Master/recordings/`, v20)

These measurements were taken with v20 (file group, FIR taps `1/N`). They have not yet been repeated with this version.

| Input | Frames in 15 s (FIR) | Before (moving averages) |
|---|---|---|
| `clip_ch6_20msps.bin` (12 MB, looped) | 74 | 77–82 |
| `Sample1_20MHz_Channel36.bin` | **635** | 837 |
| `Sample2_20MHz_Channel6.bin` | **35** | 65 |
| `Sample3_20MHz_Channel100.bin` | **767** | 1109 |

The three full recordings run without a single exception; channel 6 is the weakest (sparse
traffic in the capture), channels 36 and 100 are dense traffic.

**Why the numbers went down.** Counting is done in wall-clock time: with the two FIR filters the chain processes ~77 % of the samples it processed with the moving averages (clip: 145 vs 188 frames in 24 s, 59 vs 77 in 12 s). Not a single detection is lost — at 5 Msps both versions count the same — speed is lost, and at 20 Msps the throttle is no longer the limit and the processing becomes it. On a Pluto in real time this means a smaller margin; lowering the `samplerate` to 10e6 recovers it (at the cost of the lag of 16 already documented).

Counting: the statistics window of `pcap_stats` shows the frames per second and the totals every 0.5 s; for the total
of a run, count the packets in the pcap.

## Check against the paper (Schmidl & Cox)

The chain implements eq. (1)–(3) of the paper with the 802.11 STS (period 16 samples = 0.8 µs at 20 Msps):

| Paper | In the flowgraph |
|---|---|
| $P(d)=\sum_{m=0}^{L-1} r^*(d+m)\,r(d+m+L)$ | `d16` + `conj` + `mult` (lag 16) + `fir_c` (FIR with `N_win` taps equal to 1) |
| $R(d)=\sum_{m=0}^{L-1}\lvert r(d+m+L)\rvert^2$ | `mag2` + `fir_p` (FIR with `N_win+16` taps equal to 1) |
| $M(d)=\lvert P(d)\rvert^2/R(d)^2$ | `mag_c` + `div` → $c[n]=\lvert a[n]\rvert/p[n]$ |
| plateau of $M(d)$ | `sync_short` with `threshold` + `min_plateau` |

**The paper's filter, not a moving average.** The two sliding sums are `filter.fir_filter_ccf` and `filter.fir_filter_fff` with rectangular taps (`[1.0]*nwin` and `[1.0]*(nwin+16)`), which is the block used in the paper's flowgraph. The group delay is that of a moving average of `N` samples, `(N-1)/2`. What changes against a moving average is the cost: two FIR filters with 48 and 64 taps per sample are ~25 % heavier than the O(1) sliding sum of `moving_average` (see "Measured results").

**Why `N_win+16` in `p[n]`.** The product uses samples offset by 16, so the power window covers both ends: it guarantees $\lvert a\rvert\le p$ for the two `N_win` windows. It costs a misalignment of 8 samples between the two branches (the 48-tap FIR delays 23.5 samples, the 64-tap one delays 31.5).

**Ceiling: 0.75 for N_win = 48.** The two FIR filters are **sums** (taps equal to 1): $a[n]$ adds $N_{win}$ products and $p[n]$ adds $N_{win}+16$ powers. For the STS — constant modulus and periodic with period 16 — $\lvert a\rvert\to N_{win}A$ and $p\to(N_{win}+16)A$, so **$c\to N_{win}/(N_{win}+16)$**: 0.50 for N_win = 16, 0.75 for 48 and 0.86 for 96. A threshold above this ceiling never detects. (v17–v20 used taps `1/N`, which give a ceiling of 1; see `CHANGELOG_MASTER.md`, v21.)

**Useful range of the `threshold`.** With the ceiling at 0.75 and the noise floor of `c[n]` at about 0.1, a threshold between 0.4 and 0.7 separates the two; **0.56** is the default. The sweep measured in v20 (taps `1/N`, ceiling 1) is in `CHANGELOG_MASTER.md` and does not apply directly to this version.

**Deliberate differences from the paper:** (i) the paper uses $\lvert P\rvert^2/R^2$, here $\lvert P\rvert/R$ — a monotonic transformation, the threshold decision is the same; (ii) the paper looks for the maximum of the plateau, here threshold + `min_plateau` is used, which is what `gr-ieee802-11` offers; (iii) the fine CFO does not come from the phase between the two halves (paper), it comes from the 2 LTF (`sync_long`) and then from the 4 pilots (`frame_equalizer`) — more accurate in 802.11.

**Numerical guard.** In silence $p\to0$ and the division gave `Inf`/`NaN` (`c[n]` went off the axis). `p_eps` (+1e-9) was added before the divider: the plot no longer has `Inf`/`NaN` spikes.

## Custom blocks that would make sense (not implemented)

| Block | What for | Replaces | Effort |
|---|---|---|---|
| `sc_detector` | S&C metric with `set_window()`/`set_threshold()` **live**, output `c[n]` + detection tag | `d16`+`conj`+`mult`+`fir_c`+`mag_c`+`mag2`+`fir_p`+`div`+`sync_short` (9 blocks) | medium (Python, ~80 lines) |
| ~~`frame_counter`~~ | solved: it is the statistics window of `pcap_stats` | — | — |
| ~~`pcap_writer`~~ | solved: `pcap_stats` writes the pcap without `gr-foo` | — | — |
| `rx_source` | single source: file, list of files or SDR, with automatic scaling | `rx_src` + `gain_rx` | low |
| `snr_csv` | write `snr`, `encoding`, `freq offset` per frame to a CSV | nothing (the guide's tables are done by hand) | low |
| `csi_plot` | plot of $\lvert H(f)\rvert$ from the `csi` field of the messages | nothing | medium |

`sc_detector` is the only one that changes the guide's chain — the others are instrumentation around it.

## Known limitations

- **Pluto by default.** The Pluto group is the active one: without a Pluto connected, the flowgraph does not start until the file group is enabled instead.

- **Closing the window.** The `main()` that GRC 3.10.12 generates for `qt_gui` ends in `qapp.exec_()`
  without `stop()`/`wait()`; closing the window left the process with the flowgraph threads alive
  (and GRC's *Run* stuck). The `snippet` `fecho_seguro` is connected to the window's *Close* event and
  to `aboutToQuit`: it hides the window, starts `stop`/`wait` in a thread and ends the process at once with
  `os._exit(0)`, without waiting for `stop` to finish (the 5 s safety `Timer` written after that call is never reached).

- **Heavier S&C filter.** The two FIR filters (48 and 64 taps) cost ~25 % of throughput at 20 Msps on this machine.
- **Threshold and ceiling.** With summing taps, a threshold above `N_win/(N_win+16)` never detects; the slider goes up to 0.9.
- **Fixed radiotap fields.** Rate, channel and signal in the pcap are constants, not values of each frame.
- **Pluto gain slider.** No effect with the `slow_attack` AGC.
- The constellation shows **real traffic**: a mix of BPSK/QPSK/QAM from several frames, so it is
  a cloud and not two or four clean points as in a simulation.
- `payload`/`MCS`/noise no longer exist as controls: they now come from the received signal.
- Recordings with `Sample3` (channel 100) may have less traffic; in that case adjust `offset`.

See `CHANGELOG_MASTER.md` for the history (v21 = this version).
