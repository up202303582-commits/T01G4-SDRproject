"""Week 5 on the PlutoSDR: numbers and Figures 7-10 from the run logs.
    python week5_pluto_plots.py pluto/runs images/week5
"""
import os, re, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LOGS = sys.argv[1] if len(sys.argv) > 1 else "pluto/runs"
OUT = sys.argv[2] if len(sys.argv) > 2 else "images/week5"
os.makedirs(OUT, exist_ok=True)
SIMC, PLC, GRAY, RED, GREEN, PURP = "#2a6fdb", "#e07b20", "#8a8a8a", "#c0392b", "#2e8b57", "#6a3d9a"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": 0.3})
FS = 5e6
K = 2 * np.pi * 80 / FS          # rad per symbol per Hz at 5 MS/s
ROW = re.compile(r"PHASEPROBE frame=(\d+) nsym=(\d+) drift=([-\d.]+) flip=([-\d.]+) beta=([^ ]+) slope=(\S+)")


def load(name):
    t = open(os.path.join(LOGS, name + ".log"), errors="replace").read()
    rows = ROW.findall(t)
    betas, steps, scat = [], [], []
    for r in rows:
        b = np.unwrap(np.array([float(v) for v in r[4].split(",")]))
        if len(b) < 4:
            continue
        n = np.arange(len(b)); a = np.polyfit(n, b, 1)
        betas.append(b); steps.append(a[0]); scat.append(np.std(b - np.polyval(a, n)))
    snr = [float(x) for x in re.findall(r"\(snr \. ([-+\d.eE]+)\)", t)]
    return dict(trig=t.count("Tag Debug: short"), long=t.count("Tag Debug: long"),
                dec=t.count("VERBOSE PDU DEBUG PRINT"), betas=betas,
                step=np.median(steps), step_sd=np.std(steps), scatter=np.median(scat),
                drift=np.median([float(r[2]) for r in rows]), flip=np.mean([float(r[3]) for r in rows]),
                nsym=int(np.median([int(r[1]) for r in rows])), snr=np.mean(snr) if snr else np.nan)


def save(fig, name):
    fig.tight_layout(); fig.savefig(os.path.join(OUT, name), dpi=150); plt.close(fig); print("wrote", name)


RES = [(0, "P5_base"), (200, "P5_r200"), (500, "P5_r500"), (1000, "P5_r1000"), (2000, "P5_r2000"),
       (5000, "P5_r5000"), (10000, "P5_r10000"), (20000, "P5_r20000"), (-2000, "P5_rm2000")]
D = {f: load(n) for f, n in RES}
PRE = D[0]["step"]
print("\nExp 0/1/2  (preamble step %.4f rad/symbol = %.0f Hz)" % (PRE, PRE / K))
for f, n in RES:
    d = D[f]
    print(f"{n:12s} pred drift {K*f*d['nsym']:7.2f} meas {d['drift']:7.2f} flip {d['flip']*100:4.0f}% "
          f"step pred {K*f:.4f} meas {d['step']-PRE:.4f} ({(d['step']-PRE)/(K*f)*100-100 if f else 0:+.1f}%) "
          f"df {(d['step']-PRE)/K:8.0f} scat {d['scatter']:.3f} trig {d['trig']} long {d['long']} dec {d['dec']}")
B1 = load("P5_base1000")
print(f"base1000 nsym {B1['nsym']} drift {B1['drift']:.2f} flip {B1['flip']*100:.0f}% dec {B1['dec']} trig {B1['trig']} scat {B1['scatter']:.2f}")

NOI = [("P5_r2000", 20), ("P5_att30_r2000", 30), ("P5_att40_r2000", 40), ("P5_att45_r2000", 45)]
print("\nExp 3")
N = {}
for n, att in NOI:
    d = load(n); N[n] = d
    pred = 1 / np.sqrt(8 * 10 ** (d["snr"] / 10))
    print(f"{n:16s} att {att} snr {d['snr']:.1f} pred {pred:.3f} meas {d['scatter']:.3f} step {d['step']:.4f}±{d['step_sd']:.4f} trig {d['trig']} long {d['long']} dec {d['dec']}")
C = load("P5_att40_r0")
print(f"control att40 r0: snr {C['snr']:.1f} step {C['step']:.4f}±{C['step_sd']:.4f} scat {C['scatter']:.3f} dec {C['dec']} trig {C['trig']}")

SFO = ["P5_s20", "P5_s50", "P5_s100", "P5_s200", "P5_s20c", "P5_s20cn", "P5_s50cn", "P5_s100cn", "P5_s200cn"]
print("\nExp 4")
S = {}
for n in SFO:
    d = load(n); S[n] = d
    print(f"{n:10s} scat {d['scatter']:.3f} trig {d['trig']} long {d['long']} dec {d['dec']}")

# ---------- Fig 7: beta along one frame ----------
def typical(betas):
    d = np.array([b[-1] - b[0] for b in betas]); return betas[int(np.argmin(np.abs(d - np.median(d))))]
fig, ax = plt.subplots(figsize=(7.5, 4.4))
for f, c in [(0, GRAY), (500, GREEN), (1000, PLC), (2000, SIMC), (-2000, RED)]:
    b = typical(D[f]["betas"]); n = np.arange(len(b))
    ax.plot(n, b - b[0], color=c, lw=1.6, label=f"Δf = {f:+d} Hz")
    ax.plot(n, (K * f + PRE) * n, "--", color=c, lw=0.9)
ax.set_xlabel("OFDM symbol in the frame  n  (100-byte frame = 44 symbols)")
ax.set_ylabel("β (unwrapped, rad)")
ax.set_title("PlutoSDR: β follows 2π·Δf·80/5 MHz·n (dashed)")
ax.legend(frameon=False, ncol=2, loc="upper left")
save(fig, "fig07_pluto_beta.png")

# ---------- Fig 8: slope check + decoded ----------
SIM = {200: 204, 500: 523, 1000: 1007, 2000: 2000, 5000: 5034, 10000: 10005, 20000: 20025}
fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2))
fx = np.array([200, 500, 1000, 2000, 5000, 10000, 20000])
a.plot([100, 30000], [100, 30000], color=GRAY, lw=1, ls="--", label="measured = injected")
a.plot(fx, [SIM[f] for f in fx], "s", color=SIMC, ms=8, label="simulation (20 MS/s)")
a.plot(fx, [(D[f]["step"] - PRE) / K for f in fx], "o", color=PLC, ms=6, label="PlutoSDR (5 MS/s)")
a.set_xscale("log"); a.set_yscale("log"); a.set_xlabel("injected residual CFO res_hz (Hz)")
a.set_ylabel("Δf read from the slope of β (Hz)"); a.set_title("β measures the injected error"); a.legend(frameon=False, fontsize=9)
lab = [str(f) for f in [0] + list(fx)]
dec = [D[f]["dec"] for f in [0] + list(fx)]
cols = [RED if v < 50 else PLC for v in dec]
b.bar(range(len(dec)), dec, color=cols, width=0.6)
for i, v in enumerate(dec): b.text(i, v + 4, str(v), ha="center", fontsize=9)
b.set_xticks(range(len(dec))); b.set_xticklabels(lab, rotation=0, fontsize=9)
b.set_xlabel("res_hz (Hz)"); b.set_ylabel("decoded frames / 50 s"); b.set_ylim(0, 330)
b.set_title("Pluto: decoding with the correction")
b.annotate("20 kHz = 26 % of the\n78 kHz subcarrier spacing\n-> inter-carrier interference", xy=(7, 25), xytext=(2.2, 258),
           fontsize=9, color=RED, arrowprops=dict(arrowstyle="->", color=RED))
save(fig, "fig08_pluto_slope.png")

# ---------- Fig 9: scatter vs SNR ----------
fig, ax = plt.subplots(figsize=(7.5, 4.4))
s = np.linspace(4, 30, 200); ax.plot(s, 1 / np.sqrt(8 * 10 ** (s / 10)), color=GRAY, lw=1.5, label="prediction 1/√(2·4·SNR)")
sim = [(26.6, 0.016), (14.7, 0.064), (8.9, 0.131), (5.6, 0.207)]
ax.plot(*zip(*sim), "s", color=SIMC, ms=8, label="simulation (noise slider)")
ax.plot([N[n]["snr"] for n, _ in NOI], [N[n]["scatter"] for n, _ in NOI], "o", color=PLC, ms=8, label="PlutoSDR (TX attenuation)")
for n, att in NOI: ax.annotate(f"{att} dB", (N[n]["snr"], N[n]["scatter"]), xytext=(6, 4), textcoords="offset points", fontsize=8, color=PLC)
ax.set_yscale("log"); ax.set_xlabel("receiver SNR (dB)"); ax.set_ylabel("scatter of β around its line (rad)")
ax.set_title("How noisy is β?"); ax.legend(frameon=False, fontsize=9)
save(fig, "fig09_pluto_noise.png")

# ---------- Fig 10: SFO ----------
ppm = [20, 50, 100, 200]
fig, (a, b) = plt.subplots(2, 1, figsize=(8.5, 5.6), sharex=True)
x = np.arange(4); w = 0.38
a.bar(x - w / 2, [89.6, 0, 0, 0], w, color=GRAY, label="A: clock offset only")
a.bar(x + w / 2, [100, 100, 100, 99.8], w, color=SIMC, label="B: + matching carrier offset")
for i, v in enumerate([89.6, 0, 0, 0]):
    if v == 0: a.text(i - w / 2, 3, "0", ha="center", color=RED, fontsize=9)
a.set_ylabel("simulation\ndecoded %"); a.set_ylim(0, 118); a.legend(frameon=False, fontsize=9, ncol=2, loc="upper center")
a.set_title("Clock offset: 1000-byte frames in simulation vs 100-byte frames on the Pluto")
b.bar(x - w / 2, [S[f"P5_s{p}"]["dec"] for p in ppm], w, color=GRAY, label="A: clock offset only")
b.bar(x + w / 2, [S[f"P5_s{p}cn"]["dec"] for p in ppm], w, color=PLC, label="B: + matching carrier offset")
for i, p in enumerate(ppm):
    for dx, v in ((-w / 2, S[f"P5_s{p}"]["dec"]), (w / 2, S[f"P5_s{p}cn"]["dec"])):
        b.text(i + dx, v + 4, str(v), ha="center", fontsize=9, color=RED if v == 0 else "black")
b.text(2.55, 120, "matching CFO = −244 / −487 kHz:\noutside ±156 kHz (fs/32)", fontsize=9, color=RED, ha="center")
b.set_ylabel("Pluto\ndecoded / 50 s"); b.set_ylim(0, 260); b.legend(frameon=False, fontsize=9, ncol=2, loc="upper center")
b.set_xticks(x); b.set_xticklabels([f"{p} ppm" for p in ppm])
save(fig, "fig10_pluto_sfo.png")
