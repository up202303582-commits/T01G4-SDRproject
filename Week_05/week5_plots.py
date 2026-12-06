"""Week 5 figures, computed straight from the run logs.

Usage (from the folder that holds runs/):
    python week5_plots.py runs out_folder

Every number comes from the PHASEPROBE lines (one per frame) and the
Tag Debug / decode counts in each log.
"""
import os
import re
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

LOGS = sys.argv[1] if len(sys.argv) > 1 else "runs"
OUT = sys.argv[2] if len(sys.argv) > 2 else "."
os.makedirs(OUT, exist_ok=True)

BLUE, ORANGE, GRAY, RED, GREEN = "#2a6fdb", "#e07b20", "#8a8a8a", "#c0392b", "#2e8b57"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True,
                     "grid.alpha": 0.3})

K = 2 * np.pi * 80 / 20e6        # rad per symbol per Hz of residual CFO
NSYM = 344                       # data symbols in a 1000-byte BPSK 1/2 frame
PRE = -0.00108                   # preamble's own mean step (W5_base1000), rad/symbol
ROW = re.compile(r"PHASEPROBE frame=(\d+) nsym=(\d+) drift=([-\d.]+) "
                 r"flip=([-\d.]+) beta=([^ ]+) slope=(\S+)")


def load(name):
    t = open(os.path.join(LOGS, name + ".log"), errors="replace").read()
    rows = ROW.findall(t)
    betas = [np.unwrap(np.array([float(v) for v in r[4].split(",")])) for r in rows]
    steps, scat = [], []
    for b in betas:
        n = np.arange(len(b))
        a = np.polyfit(n, b, 1)
        steps.append(a[0])
        scat.append(np.std(b - np.polyval(a, n)))
    return dict(trig=t.count("Tag Debug: short"), long=t.count("Tag Debug: long"),
                dec=t.count("VERBOSE PDU DEBUG PRINT"), betas=betas,
                flip=np.array([float(r[3]) for r in rows]),
                drift=np.array([float(r[2]) for r in rows]),
                step=np.mean(steps), step_sd=np.std(steps), n=len(steps),
                scatter=np.mean(scat))


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name), dpi=150)
    plt.close(fig)
    print("wrote", name)


RES = [(0, "W5_base1000"), (200, "W5_r200"), (500, "W5_r500"), (1000, "W5_r1000"),
       (2000, "W5_r2000"), (5000, "W5_r5000"), (10000, "W5_r10000"),
       (20000, "W5_r20000"), (-2000, "W5_rm2000")]
D = {f: load(n) for f, n in RES}


def typical(betas):
    """Frame whose total drift is closest to the median of the run."""
    d = np.array([b[-1] - b[0] for b in betas])
    return betas[int(np.argmin(np.abs(d - np.median(d))))]


# ---- Figure 1: beta along one frame -------------------------------------
fig, ax = plt.subplots(figsize=(7.5, 4.4))
n = np.arange(NSYM + 1)
for f, c in [(0, GRAY), (500, GREEN), (1000, ORANGE), (2000, BLUE), (-2000, RED)]:
    b = typical(D[f]["betas"])
    ax.plot(np.arange(len(b)), b - b[0], color=c, lw=1.4, label=f"Δf = {f:+d} Hz")
    ax.plot(n, (K * f + PRE) * n, "--", color=c, lw=0.9, alpha=0.8)
ax.set_xlabel("OFDM symbol in the frame  n")
ax.set_ylabel("β (unwrapped, rad)")
ax.set_title("β follows a straight line; dashed = 2π·Δf·80/20 MHz·n")
ax.legend(frameon=False, ncol=2, loc="upper left")
save(fig, "fig01_beta_vs_symbol.png")

# ---- Figure 2: wrong-side fraction without correction ---------------------
pos = [f for f, _ in RES if f >= 0]
fig, ax = plt.subplots(figsize=(7.5, 4.2))
x = np.arange(len(pos))
ax.bar(x - 0.2, [100 * D[f]["flip"].mean() for f in pos], 0.38, color=ORANGE,
       label="symbols on the wrong side WITHOUT the β correction")
ax.bar(x + 0.2, [100 * D[f]["dec"] / D[f]["trig"] for f in pos], 0.38, color=BLUE,
       label="frames decoded WITH the correction")
ax.axhline(50, color=GRAY, ls=":", lw=1)
ax.text(len(pos) - 0.5, 52, "50 % = guessing", ha="right", color=GRAY, fontsize=9)
ax.set_xticks(x, [f"{f}" for f in pos])
ax.set_xlabel("injected residual CFO Δf (Hz), 1000-byte frames")
ax.set_ylabel("%")
ax.set_ylim(0, 112)
ax.legend(frameon=False, loc="upper left", fontsize=9)
ax.set_title("Exp 1 — why the pilot phase correction is needed")
save(fig, "fig02_flip_vs_cfo.png")

# ---- Figure 3: slope measured vs injected ---------------------------------
inj = [f for f, _ in RES if f != 0]
meas = [(D[f]["step"] - PRE) / K for f in inj]
fig, ax = plt.subplots(figsize=(6.2, 5))
lim = 22000
ax.plot([-lim, lim], [-lim, lim], "--", color=GRAY, lw=1, label="measured = injected")
ax.plot(inj, meas, "o", ms=8, color=BLUE, label="slope of β → Δf")
for f, m in zip(inj, meas):
    ax.annotate(f"{m:.0f}", (f, m), textcoords="offset points", xytext=(6, -12), fontsize=8)
ax.set_xscale("symlog", linthresh=200)
ax.set_yscale("symlog", linthresh=200)
ax.set_xlabel("injected Δf (Hz)")
ax.set_ylabel("Δf from the fitted slope of β (Hz)")
ax.set_title("Exp 2 — β measures the injected error")
ax.legend(frameon=False, loc="upper left")
save(fig, "fig03_slope_check.png")

# ---- Figure 4: noise ------------------------------------------------------
NZ = [(0.05, "W5_r2000", 26.6), (0.2, "W5_n02", 14.7), (0.4, "W5_n04", 8.9), (0.6, "W5_n06", 5.6)]
DN = {z: load(nm) for z, nm, _ in NZ}
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2))
for (z, _, snr), c in zip(NZ, [GRAY, GREEN, ORANGE, RED]):
    b = typical(DN[z]["betas"])
    a1.plot(np.arange(len(b)), b - b[0], color=c, lw=1, label=f"noise {z} ({snr} dB)")
a1.plot(n, K * 2000 * n, "k--", lw=1, label="injected 2000 Hz")
a1.set_xlabel("symbol n")
a1.set_ylabel("β (rad)")
a1.set_title("β along one frame, Δf = 2000 Hz")
a1.legend(frameon=False, fontsize=8, loc="upper left")
zz = np.linspace(0.03, 0.65, 100)
snr_lin = 10 ** ((26.6 - 20 * np.log10(zz / 0.05)) / 10)
a2.plot(zz, 1 / np.sqrt(2 * 4 * snr_lin), "--", color=GRAY, label="predicted 1/√(2·4·SNR)")
a2.plot([z for z, *_ in NZ], [DN[z]["scatter"] for z, *_ in NZ], "o", ms=8, color=BLUE,
        label="measured scatter of β")
for z, *_ in NZ:
    pct = 100 * DN[z]["dec"] / DN[z]["trig"]
    a2.annotate(f"{pct:.0f} % decoded", (z, DN[z]["scatter"]), textcoords="offset points",
                xytext=(-8, 9), fontsize=8, ha="right")
a2.set_xlabel("noise amplitude")
a2.set_ylabel("rad")
a2.set_title("Exp 3 — noise on β")
a2.legend(frameon=False, fontsize=9, loc="upper left")
save(fig, "fig04_noise.png")

# ---- Figure 5: SFO part A vs part B ---------------------------------------
PPM = [20, 50, 100, 200]
A = {p: load(f"W5_s{p}") for p in PPM}
B = {p: load(f"W5_s{p}cn") for p in PPM}
WS = load("W5_s20c")
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2))
x = np.arange(len(PPM))
W = 0.27
a1.bar(x - W, [100 * A[p]["dec"] / A[p]["trig"] for p in PPM], W, color=ORANGE,
       label="A: clock error alone")
a1.bar([0], [0.8], W, color=RED, label="B: wrong sign (+CFO)")
a1.bar(x + W, [100 * B[p]["dec"] / B[p]["trig"] for p in PPM], W, color=BLUE,
       label="B: matching carrier offset")
a1.text(0, 3, "0", ha="center", fontsize=8, color=RED)
for i, p in enumerate(PPM):
    for dx, d in [(-W, A[p]), (W, B[p])]:
        a1.text(i + dx, 100 * d["dec"] / d["trig"] + 2, f"{100*d['dec']/d['trig']:.0f}",
                ha="center", fontsize=8)
a1.set_xticks(x, [f"{p} ppm" for p in PPM])
a1.set_ylabel("frames decoded (%)")
a1.set_ylim(0, 135)
a1.set_title("Exp 4 — sampling clock offset")
a1.legend(frameon=False, fontsize=8, loc="upper center", ncol=2)
k = np.arange(-26, 27)
for p, c in zip(PPM, [GREEN, ORANGE, RED, "#7d3c98"]):
    a2.plot(k, 2 * np.pi * k * 80 * p * 1e-6 * NSYM / 64, color=c, lw=1.5, label=f"{p} ppm")
for kp in (-21, -7, 7, 21):
    a2.axvline(kp, color=GRAY, lw=0.8, ls=":")
a2.text(21, -13.5, "pilots", ha="center", fontsize=8, color=GRAY)
a2.set_xlabel("subcarrier index k")
a2.set_ylabel("phase at the last symbol (rad)")
a2.set_title("The clock error is a tilt, not a common angle")
a2.legend(frameon=False, fontsize=8, loc="upper left")
save(fig, "fig05_sfo.png")

# ---- console summary (for the tables) -------------------------------------
print("\nExp 1/2: f, trig, long, dec, flip%, drift, step-pre, Hz, scatter")
for f, _ in RES:
    d = D[f]
    print(f, d["trig"], d["long"], d["dec"], round(100 * d["flip"].mean(), 1),
          round(d["drift"].mean(), 2), round(d["step"] - PRE, 5), round((d["step"] - PRE) / K),
          round(d["scatter"], 4))
print("Exp 3:", [(z, DN[z]["trig"], DN[z]["dec"], round(DN[z]["scatter"], 3),
                  round(DN[z]["step"] - PRE, 4), round(DN[z]["step_sd"] / np.sqrt(DN[z]["n"]), 4))
                 for z, *_ in NZ])
print("Exp 4 A:", [(p, A[p]["trig"], A[p]["dec"], round(A[p]["scatter"], 3)) for p in PPM])
print("Exp 4 B:", [(p, B[p]["trig"], B[p]["dec"], round(B[p]["scatter"], 3)) for p in PPM])
