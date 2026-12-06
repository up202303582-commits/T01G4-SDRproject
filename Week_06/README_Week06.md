# Week 6 — From *soft-bit* to MPDU: deinterleaving, Viterbi, descrambler and MAC

> **CDIG 2025/26 · SDR Project · IEEE 802.11a/g/p OFDM receiver in GNU Radio**
> Basis: Bloessl *et al.* (SRIF'13), section 2.8
> Flowgraph: [`demo_s6_mac_pipeline.grc`](demo_s6_mac_pipeline.grc)

The last stage is the one that turns 48 numbers per symbol into an **Ethernet/Wi-Fi frame visible in Wireshark**. It is also the one with the most "plumbing" inherited from the standard: permutations, puncturing, a convolutional code and an LFSR whose state the receiver has to guess — and it does guess it, without being told.

---

## 1. What is inside `OFDM Decode MAC`

A single GRC block hides six operations:

```
48 soft-bits/symbol
   │
   ├─(1) demodulation   ──►  bits of the MCS indicated by SIGNAL
   ├─(2) deinterleaving (2 permutations, depend on N_BPSC and N_CBPS)
   ├─(3) depuncturing   (reinsertion of the erased bits)
   ├─(4) Viterbi        (K=7, g0=133₈, g1=171₈)
   ├─(5) descrambling   (LFSR x⁷+x⁴+1, state deduced from SERVICE)
   └─(6) MPDU assembly + FCS check  ──► PDU
```

### 1.1 Demodulation

For each subcarrier, the *soft-bit* is interpreted according to the MCS constellation: BPSK (1 bit), QPSK (2), 16-QAM (4) or 64-QAM (6). Each OFDM symbol produces $N_{CBPS}=48\cdot N_{BPSC}$ coded bits.

### 1.2 Deinterleaving

The transmitter interleaves the bits so that a *burst* of errors on the channel is spread over several codewords. There are two permutations:

**First** (blocks of 16 columns, $N_{ROW}=N_{CBPS}/16$):

$$i = N_{ROW}\cdot\left(k \bmod 16\right) + \left\lfloor \frac{k}{16}\right\rfloor,
\qquad k=0,\dots,N_{CBPS}-1.$$

**Second** (rotation by $s=\max(N_{BPSC}/2,1)$):

$$j = s\left\lfloor\frac{i}{s}\right\rfloor
+ \left(i + N_{CBPS} - \left\lfloor\frac{16\,i}{N_{CBPS}}\right\rfloor\right)\bmod s.$$

The receiver applies the inverse permutation. For SIGNAL (BPSK 1/2, 48 bits) the implementation simply uses the fixed table

```
0  3  6  9 12 15 18 21 24 27 30 33 36 39 42 45
1  4  7 10 13 16 19 22 25 28 31 34 37 40 43 46
2  5  8 11 14 17 20 23 26 29 32 35 38 41 44 47
```

which is the transpose of a $16\times3$ matrix — the same idea, with $N_{BPSC}=1$.

### 1.3 Depuncturing and Viterbi

The mother code is a rate-1/2 convolutional code, $K=7$:

$$g_0=133_8=1011011_2,\qquad g_1=171_8=1111001_2.$$

Rates 2/3 and 3/4 are obtained by **erasing** bits (puncturing): out of every 4 coded bits 3 are transmitted (rate 2/3), or out of every 6, 4 are transmitted (rate 3/4). The receiver inserts a neutral metric (0) in the erased positions and Viterbi reconstructs the most likely path through the trellis — 64 states.

The implemented Viterbi (`viterbi_decoder`) uses the soft metrics described in Week 5; this is where those 8 bits per value turn into real gain.

### 1.4 Descrambling — the most elegant trick in 802.11a

The *scrambler* is a 7-bit LFSR with feedback

$$x^7 + x^4 + 1,$$

initialised by the transmitter with a pseudo-random state. Without knowing it, the receiver cannot decode. But:

- the **SERVICE** field is the first 16 bits of the PSDU and its **first 7 bits are zero** by the standard (reserved);
- since the *scrambler* XORs the sequence with the current state, the first 7 transmitted bits are exactly **the 7 bits of the initial state** (0 XOR state = state);
- so the receiver reads the state directly from the first 7 bits and the implementation uses a **128-entry table** to map it.

There is no negotiation, nor a state field: the information is implicitly in the first bits. This is the complete answer to the lab guide question *"how can the receiver decode without knowing the initial state?"*.

### 1.5 MPDU assembly and FCS

The result is a sequence of bytes whose length is the `LENGTH` from SIGNAL (there is no delimiter in the stream). The FCS is the **CRC-32** of the first $L-4$ bytes; if it does not match, the frame is discarded (or flagged, depending on the mode).

---

## 2. 802.11 frame format and delimitation

| Field | Bytes | Content |
|---|---|---|
| Frame Control | 2 | version, type, subtype, flags |
| Duration/ID | 2 | duration (NAV) |
| Address 1 | 6 | receiver |
| Address 2 | 6 | transmitter |
| Address 3 | 6 | BSSID / source |
| Sequence Control | 2 | sequence and fragment number |
| Payload | variable | data (LLC/SNAP + payload) |
| FCS | 4 | CRC-32 |

**How is a frame delimited?** Unlike HDLC (flag `01111110` + *bit stuffing*) or Ethernet (preamble + SFD + implicit length), in 802.11 delimitation is **hierarchical**:

1. the PHY marks the start with the preamble (detected by the autocorrelation);
2. the PHY gives the length in **bytes** in SIGNAL (LENGTH field);
3. the MAC trusts that length and checks integrity with the FCS.

There is no escape character and no "end of frame" over the air: the length comes from a physical field, protected by parity, and the validation is statistical (CRC). This is the conceptual difference from what was learnt in Computer Networks — and the reason why an error in SIGNAL is fatal.

---

## 3. Receiver outputs

| Output | Block | Use |
|---|---|---|
| pcap (DLT 127) | `foo_wireshark_connector` + `blocks_file_sink` | open in Wireshark |
| PDU socket TCP 52001 | `network_socket_pdu` (`TCP_SERVER`) | `netcat`, external application |
| Log | `ieee802_11_parse_mac` (`log=True`) | see headers in the terminal |

### 3.1 Commands

```bash
# terminal 1: run the flowgraph
gnuradio-companion demo_s6_mac_pipeline.grc

# terminal 2: receive the raw PDUs
ncat 127.0.0.1 52001 | xxd | head

# Wireshark: open cdig_80211a.pcap (generated in the flowgraph folder)
# useful filters:
#   wlan.fc.type_subtype == 0x20     (Data)
#   wlan.addr == 23:23:23:23:23:23   (simulated transmitter)
#   frame.len == 34
```

> On Windows, `network_socket_pdu` opens a TCP port: if `ncat` does not connect, check the *firewall* rule for the Radioconda Python process.

### 3.2 What is expected to be seen

- `wlan.fc.type_subtype = 0x20` (Data), `wlan.addr` equal to those configured in `mac_tx` (`src 23:23:…`, `dst 42:42:…`);
- `frame.len = 34` for `payload_len = 10`: 24 B of MAC header + 10 B of payload. The FCS (4 B) does **not** appear, because it is checked and removed before the PDU is emitted — it is the `frame bytes` tag (38) that reports the length of the received PSDU;
- repeated payload (`0x41` = `'A'`), because `msg_strobe` generates a vector of 0x41;
- since the FCS has already been validated upstream, Wireshark should not flag *bad FCS*; if the frame appears truncated or "malformed", the problem is in the SIGNAL length, not in the CRC.

---

## 4. Experimental protocol

| Experiment | Variable | Expected result |
|---|---|---|
| A | `payload_len` 0→200 | `frame.len` follows (+24) and the pcap grows |
| B | `encoding` BPSK→64QAM | higher data rate, fewer frames at the same noise |
| C | `noise` 0.01→0.30 | with BPSK it holds; with 64-QAM it drops to zero |
| D | `threshold` 0.56→0.80 | loses all frames (Week 2) |
| E | `delay` 320→300 | loses all frames (Week 3) |

Experiments D and E are the proof that the complete pipeline does not "compensate" for synchronisation errors: it fails cleanly and totally.

---

## 5. Critical analysis

- **The FCS is the judge.** The percentage of frames with a valid FCS is the only honest PDR metric; counting emitted PDUs without checking the FCS overestimates the performance.
- **Without radiotap there is no RSSI/SNR in the pcap.** `foo_wireshark_connector` uses DLT 127 (plain 802.11). To bring physical metrics into Wireshark, radiotap would be needed (DLT 127 with header) — future work.
- **The length comes from the PHY.** An error in SIGNAL produces a wrong "length" and the MAC tries to read more/fewer symbols; the FCS fails. It is the practical manifestation of the PHY→MAC dependency.
- **The chain is monolithic.** `decode_mac` bundles six operations; to experiment with (for example) a Viterbi with different metrics you have to touch the C++ code, not the GRC. It is the most relevant *design* limitation for the "attempt to implement a new block" criterion.

---

## 6. *Problem solving*

| Symptom | Cause | Fix |
|---|---|---|
| Empty pcap | wrong relative/absolute path, or no frame decoded | use an absolute path; confirm `parse` with `log=True` |
| pcap with frames but Wireshark says "malformed" | wrong DLT | ensure `tech=127` |
| `ncat` with no data | firewall / port in use | allow Python in the firewall; change the port |
| Invalid FCS on many frames | marginal SNR, CFO, QAM | lower MCS, raise gain, see Week 3/4 |
| Duplicate frames in the pcap | false triggers from `sync_short` | raise `threshold`/`min_plateau` |
| Nothing decodes with everything "working" | `delay` ≠ `sync_length` | make them equal |

---

## 7. Checklist and suggested commits

- [ ] List of the six operations inside `decode_mac`
- [ ] Interleaving formulas (the two permutations) and SIGNAL example
- [ ] Viterbi: $K$, polynomials, puncturing 2/3 and 3/4
- [ ] Complete explanation of the descrambler and the SERVICE trick
- [ ] MAC format + delimitation discussion (comparison with HDLC/Ethernet)
- [ ] pcap opened in Wireshark with a screenshot
- [ ] Experiments D and E (total failure)

```
s6: complete pipeline up to parse_mac + pcap DLT 127 + socket 52001
s6: description of decode_mac (deinterleaving, Viterbi, descrambler)
s6: payload_len vs frame.len experiment in Wireshark
s6: failure table (threshold/delay) in the complete pipeline
```
