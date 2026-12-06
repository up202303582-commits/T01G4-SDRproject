"""Week 4 figures. Edit the DATA section as you fill your tables, then run:
    python week4_plots.py
It writes fig1_peaks_vs_noise.png, fig2_sync_length.png, fig3_delay_offset.png
next to this script.
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
BLUE, ORANGE, GRAY, RED = "#2a6fdb", "#e07b20", "#8a8a8a", "#c0392b"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True,
                     "grid.alpha": 0.3})

# ======================= DATA (edit me) =======================
# Exp 1: noise amplitude -> measured normalised peaks (T1, T2)
EXP1 = {0.05: (1.00, 1.00), 0.30: (0.96, 0.96), 0.60: (0.87, 0.84)}

# Exp 2: sync_length -> (aligned tags, decoded frames)
EXP2 = {160: (323, 0), 192: (271, 0), 208: (313, 0), 210: (353, 0), 217: (335, 0),
        220: (317, 317), 223: (323, 323), 224: (462, 462), 240: (317, 317),
        256: (315, 315), 320: (294, 294), 480: (317, 317)}

# Exp 3: delay_offset -> (triggers, decoded).  None = not measured yet
EXP3 = {-16: None, -8: None, 24: None, -4: (299, 299), -2: (319, 186), -1: (298, 298), 0: (302, 302),
        1: (319, 319), 2: (313, 313), 4: (330, 330), 8: (455, 0), 12: (323, 323), 16: (316, 0), 20: (305, 183)}
# Exp 3 with 64QAM 3/4: delay_offset -> (triggers, decoded)
EXP3Q = {-1: (515, 203), 0: (310, 310), 1: (315, 315), 4: (313, 313)}

# Exp 5: noise -> (receiver SNR estimate dB, triggers, sync_long tags, decoded, CFO rms Hz)
EXP5 = {0.05: (26.6, 467, 467, 467, 302), 0.10: (20.7, 360, 360, 360, 612),
        0.20: (14.7, 320, 320, 320, 1228), 0.30: (11.2, 308, 308, 308, 1843),
        0.40: (8.9, 311, 311, 311, 2454), 0.50: (7.0, 302, 302, 302, 3078),
        0.60: (5.6, 339, 339, 338, 3563)}
# Week 3 simulation (Section 2.4): SNR dB -> RMS CFO error Hz
WEEK3_CFO = {5: 3547, 10: 1987, 15: 1121, 20: 632, 30: 200}
# ==============================================================


def fig1():
    noise = np.linspace(0.01, 0.75, 200)
    snr = 1 / noise**2
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.plot(noise, np.sqrt(snr / (1 + snr)), "--", color=GRAY,
            label="predicted  √(SNR/(1+SNR))")
    n = sorted(EXP1)
    ax.plot(n, [EXP1[k][0] for k in n], "o", ms=9, color=BLUE, label="measured T1 peak")
    ax.plot(n, [EXP1[k][1] for k in n], "s", ms=8, color=ORANGE, label="measured T2 peak")
    for k in n:
        ax.annotate(f"{20*np.log10(1/k):.1f} dB", (k, EXP1[k][1]),
                    textcoords="offset points", xytext=(0, -18), ha="center",
                    fontsize=9, color="#444")
    ax.set_xlabel("noise amplitude")
    ax.set_ylabel("normalised matched-filter peak")
    ax.set_ylim(0.6, 1.05)
    ax.set_title("Exp 1 — LTS matched-filter peak vs noise")
    ax.legend(loc="lower left", frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig1_peaks_vs_noise.png"), dpi=160)


def fig2():
    L = sorted(EXP2)
    tags = [100 * EXP2[k][0] / max(EXP2[k][0], 1) for k in L]
    dec = [100 * EXP2[k][1] / max(EXP2[k][0], 1) for k in L]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.axvspan(217, 220, color=RED, alpha=0.12)
    ax.text(218.5, 50, "edge\n217–220", ha="center", color=RED, fontsize=9)
    ax.plot(L, tags, "s--", color=GRAY, ms=6, label="aligned (wifi_start tag) %")
    ax.plot(L, dec, "o-", color=BLUE, ms=8, lw=2, label="decoded %")
    ax.set_xlabel("sync_length (= delay) [samples]")
    ax.set_ylabel("% of triggered frames")
    ax.set_ylim(-5, 110)
    ax.set_title("Exp 2 — a tag is not proof: decoding needs the 2nd LTS peak")
    ax.legend(loc="center right", frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig2_sync_length.png"), dpi=160)


def fig3():
    taus = np.arange(-24, 25)
    th = np.pi * taus / 32
    pilot = np.abs(np.cos(14 * th) * np.cos(7 * th))   # pilot-sum size / 4
    fig, ax = plt.subplots(figsize=(8.5, 4.6))
    ax.axvspan(0, 16, color="#2e9e5b", alpha=0.08)
    ax.text(8, 1.17, "inside the cyclic prefix (0 … +16)", ha="center",
            fontsize=9, color="#2e7d4a")
    x, y, miss = [], [], []
    for k, v in sorted(EXP3.items()):
        if v is None:
            miss.append(k)
        else:
            x.append(k); y.append(v[1] / max(v[0], 1))
    ax.bar(x, y, width=0.8, color=BLUE, alpha=0.85, label="measured BPSK 1/2: decoded / triggers")
    ax.plot(taus, pilot, "o", ms=4, color=GRAY,
            label="predicted pilot-sum size |cos14θ·cos7θ|, θ = πτ/32")
    z = pilot < 1e-6
    ax.plot(taus[z], pilot[z], "X", ms=10, color=RED, clip_on=False,
            label="predicted size = 0 → phase estimate impossible")
    for k in miss:   # not counted: constellation gone in the screenshot
        ax.text(k, 0.04, "gone", ha="center", color="#555", fontsize=8, rotation=90)
    qx = sorted(EXP3Q); qy = [EXP3Q[k][1] / EXP3Q[k][0] for k in qx]
    ax.plot(qx, qy, "D", ms=8, color=ORANGE, mec="white", mew=1.2, zorder=5,
            label="measured 64QAM 3/4: decoded / triggers")
    for k in (8, 16):
        ax.annotate(f"hole +{k}", (k, 0.0), xytext=(k, 0.45), ha="center",
                    color=RED, fontsize=9,
                    arrowprops=dict(arrowstyle="->", color=RED, lw=1))
    ax.set_xlim(-25, 25); ax.set_ylim(0, 1.25)
    ax.set_xlabel("delay_offset τ = delay − sync_length [samples]")
    ax.set_ylabel("fraction")
    ax.set_title("Exp 3 — FFT-window shift: decoding fails where the pilot sum is zero")
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig3_delay_offset.png"), dpi=160)


def fig4():
    n = sorted(EXP5)
    snr = [EXP5[k][0] for k in n]
    trig = [EXP5[k][1] for k in n]
    tags = [100 * EXP5[k][2] / EXP5[k][1] for k in n]
    dec = [100 * EXP5[k][3] / EXP5[k][1] for k in n]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.plot(snr, tags, "s--", color=GRAY, ms=7, label="Sync Long tags / triggers")
    ax.plot(snr, dec, "o-", color=BLUE, ms=8, lw=2, label="decoded / triggers")
    for x, k in zip(snr, n):
        ax.annotate(f"noise {k}", (x, 100), textcoords="offset points",
                    xytext=(0, 10), ha="center", fontsize=8, color="#444", rotation=45)
    ax.set_xlabel("SNR estimated by the receiver [dB]")
    ax.set_ylabel("% of triggered frames")
    ax.set_ylim(90, 104); ax.invert_xaxis()
    ax.set_title("Exp 5 — alignment never fails before decoding (BPSK 1/2)")
    ax.legend(loc="lower left", frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig4_snr.png"), dpi=160)


def fig5():
    n = sorted(EXP5)
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.plot([EXP5[k][0] for k in n], [EXP5[k][4] for k in n], "o-", color=BLUE,
            ms=8, lw=2, label="Week 4, GRC loopback (this page)")
    w = sorted(WEEK3_CFO)
    ax.plot(w, [WEEK3_CFO[k] for k in w], "s--", color=ORANGE, ms=7,
            label="Week 3, scripted simulation (Sec. 2.4)")
    ax.set_yscale("log")
    ax.set_xlabel("SNR [dB]"); ax.set_ylabel("RMS error of CFO estimate [Hz]")
    ax.set_title("Exp 5 — CFO estimation error vs SNR (true CFO = 0)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(os.path.join(HERE, "fig5_cfo_error.png"), dpi=160)


def fig6():
    """Pilot phasors after a timing shift of tau samples (training symbol)."""
    taus = [0, 4, 8, 12, 16]
    fig, axs = plt.subplots(1, len(taus), figsize=(13, 3.2))
    for ax, tau in zip(axs, taus):
        th = np.pi * tau / 32
        vec = [np.exp(1j * k * th) for k in (-21, -7, 7, 21)]
        p = 0j
        for v, c in zip(vec, ["#2a6fdb", "#e07b20", "#2e9e5b", "#8e44ad"]):
            ax.annotate("", xy=((p + v).real, (p + v).imag), xytext=(p.real, p.imag),
                        arrowprops=dict(arrowstyle="->", color=c, lw=2))
            p = p + v
        ax.annotate("", xy=(p.real, p.imag), xytext=(0, 0),
                    arrowprops=dict(arrowstyle="->", color=RED, lw=2.5))
        ax.set_xlim(-4.5, 4.5); ax.set_ylim(-3, 3); ax.set_aspect("equal")
        ax.axhline(0, color="#ccc", lw=.6); ax.axvline(0, color="#ccc", lw=.6)
        ax.set_xticks([]); ax.set_yticks([])
        ax.set_title(f"τ = +{tau}  →  |sum| = {abs(p):.2f}" if tau else "τ = 0  →  |sum| = 4",
                     fontsize=10, color=RED if abs(p) < 1e-6 else "black")
    fig.suptitle("The 4 pilots (k = −21, −7, +7, +21) rotate by 2π·k·τ/64; red = their sum. "
                 "At τ = 8 and 16 they cancel.", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.9))
    fig.savefig(os.path.join(HERE, "fig6_pilot_phasors.png"), dpi=160)


if __name__ == "__main__":
    fig1(); fig2(); fig3(); fig4(); fig5(); fig6()
    print("wrote fig1_peaks_vs_noise.png, fig2_sync_length.png, fig3_delay_offset.png")
