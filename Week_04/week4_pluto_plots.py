"""Week 4 - over-the-air (PlutoSDR) figures.
Numbers come from runs/P4_*.log (40 s each), counted with p4stats.py.
    python week4_pluto_plots.py   -> fig11..fig14 in images/week4/
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "images", "week4")
SIM, PLUTO, Q, GRAY, RED = "#2a6fdb", "#e07b20", "#6a3d9a", "#8a8a8a", "#c0392b"
plt.rcParams.update({"font.size": 11, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.3})

# ----------------------------- DATA -----------------------------
# sync_length -> decoded: simulation (% of triggers) and Pluto (frames per 40 s)
SL_SIM = {160: 0, 192: 0, 208: 0, 217: 0, 220: 100, 224: 100, 240: 100, 480: 100}
SL_PL = {160: 0, 192: 212, 208: 234, 217: 209, 220: 220, 224: 194, 240: 163, 480: 215}
# delay_offset tau -> decoded
D_SIM = {-16: 0, -8: 0, -4: 100, -2: 58, -1: 100, 0: 100, 1: 100, 2: 100, 4: 100,
         8: 0, 12: 100, 16: 0, 20: 60, 24: 0}
D_PL = {-16: 0, -8: 0, -4: 169, -2: 0, -1: 0, 0: 177, 1: 160, 2: 143, 4: 161,
        8: 144, 12: 170, 16: 167, 20: 13, 24: 0}
Q_SIM = {-1: 39, 0: 100, 2: 59, 12: 86}
Q_PL = {-1: 0, 0: 164, 2: 102, 12: 113}
# TX attenuation dB -> (receiver SNR dB, decoded per 40 s, CFO RMS Hz)
ATT = {10: (29.8, 171, 69), 20: (22.5, 161, 304), 40: (9.9, 82, 618),
       55: (None, 0, None), 65: (None, 0, None), 75: (None, 0, None)}
# CFO set (Hz) -> (coarse Hz, fine/total Hz, decoded)
CFO = {0: (-15, 20, 177), 20e3: (19231, 19959, 157), 50e3: (49802, 49969, 155),
       100e3: (99725, 99886, 194), -100e3: (-99791, -99828, 171),
       140e3: (139732, 139894, 165), 170e3: (-142278, -142224, 0)}
FS = 5e6
# ----------------------------------------------------------------


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, name), dpi=130)
    plt.close(fig)


def fig_sync_length():
    x = list(SL_SIM)
    pos = np.arange(len(x))
    fig, (a, b) = plt.subplots(2, 1, figsize=(9, 5.2), sharex=True)
    a.bar(pos, [SL_SIM[k] for k in x], color=SIM, width=0.6)
    a.set_ylabel("simulation\ndecoded %"); a.set_ylim(0, 115)
    b.bar(pos, [SL_PL[k] for k in x], color=PLUTO, width=0.6)
    b.set_ylabel("Pluto\nframes / 40 s"); b.set_ylim(0, 270)
    for p, k in zip(pos, x):
        if SL_PL[k] == 0:
            b.text(p, 8, "0", ha="center", color=RED, fontweight="bold")
        if SL_SIM[k] == 0:
            a.text(p, 4, "0", ha="center", color=RED, fontweight="bold")
    b.set_xticks(pos); b.set_xticklabels(x); b.set_xlabel("sync_length (= delay), samples")
    a.set_title("Search window: simulation edge at 220, Pluto edge between 160 and 192")
    save(fig, "fig11_pluto_sync_length.png")


def fig_delay():
    x = list(D_SIM)
    pos = np.arange(len(x))
    fig, (a, b) = plt.subplots(2, 1, figsize=(10, 5.6), sharex=True)
    a.bar(pos, [D_SIM[k] for k in x], color=SIM, width=0.6, label="BPSK 1/2")
    a.plot([pos[x.index(k)] for k in Q_SIM], list(Q_SIM.values()), "D", color=Q, ms=8, label="64QAM 3/4")
    a.set_ylabel("simulation\ndecoded %"); a.set_ylim(0, 118); a.legend(loc="upper left", fontsize=9)
    b.bar(pos, [D_PL[k] for k in x], color=PLUTO, width=0.6, label="BPSK 1/2")
    b.plot([pos[x.index(k)] for k in Q_PL], list(Q_PL.values()), "D", color=Q, ms=8, label="64QAM 3/4")
    b.set_ylabel("Pluto\nframes / 40 s"); b.set_ylim(0, 215); b.legend(loc="upper left", fontsize=9)
    for ax, d in ((a, D_SIM), (b, D_PL)):
        for p, k in zip(pos, x):
            if d[k] == 0:
                ax.text(p, ax.get_ylim()[1] * 0.03, "0", ha="center", color=RED, fontweight="bold")
    b.set_xticks(pos); b.set_xticklabels([f"{k:+d}" if k else "0" for k in x])
    b.set_xlabel("delay_offset τ (samples)   ← window late (ISI) | window early (inside CP) →")
    a.set_title("Alignment precision: the +8/+16 holes disappear over the air, −1/−2 fail instead")
    save(fig, "fig12_pluto_delay_offset.png")


def fig_att():
    x = list(ATT)
    pos = np.arange(len(x))
    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 3.8))
    snr = [ATT[k][0] for k in x]
    a.plot([p for p, s in zip(pos, snr) if s is not None], [s for s in snr if s is not None],
           "o-", color=PLUTO, lw=2, ms=8)
    for p, s in zip(pos, snr):
        if s is None:
            a.text(p, 2, "no frame", ha="center", color=RED, fontsize=9, rotation=90, va="bottom")
    a.set_xticks(pos); a.set_xticklabels(x); a.set_xlabel("TX attenuation (dB)")
    a.set_ylabel("receiver SNR (dB)"); a.set_ylim(0, 35); a.set_title("Receiver SNR estimate")
    b.bar(pos, [ATT[k][1] for k in x], color=PLUTO, width=0.6)
    for p, k in zip(pos, x):
        b.text(p, ATT[k][1] + 4, str(ATT[k][1]), ha="center", fontsize=9,
               color=RED if ATT[k][1] == 0 else "black")
    b.set_xticks(pos); b.set_xticklabels(x); b.set_xlabel("TX attenuation (dB)")
    b.set_ylabel("decoded frames / 40 s"); b.set_ylim(0, 200); b.set_title("Decoded frames")
    save(fig, "fig13_pluto_tx_att.png")


def fig_cfo():
    s = np.array(list(CFO)) / 1e3
    c = np.array([v[0] for v in CFO.values()]) / 1e3
    f = np.array([v[1] for v in CFO.values()]) / 1e3
    lim = FS / 32 / 1e3
    fig, ax = plt.subplots(figsize=(7.5, 5))
    ax.axhspan(-lim, lim, color=GRAY, alpha=0.08)
    ax.axhline(lim, color=GRAY, ls=":", lw=1); ax.axhline(-lim, color=GRAY, ls=":", lw=1)
    ax.text(-190, lim + 6, f"+fs/32 = {lim:.0f} kHz", color=GRAY, fontsize=9)
    ax.text(-190, -lim - 16, f"−fs/32 = −{lim:.0f} kHz", color=GRAY, fontsize=9)
    ax.plot([-180, 180], [-180, 180], color=GRAY, lw=1, ls="--", label="measured = set")
    ax.plot(s, c, "s", color=SIM, ms=8, label="coarse (Sync Short)")
    ax.plot(s, f, "o", color=PLUTO, ms=5, label="fine / total (Sync Long)")
    ax.annotate("set 170 kHz → read as −142 kHz\n(0 frames decoded)", xy=(170, -142), xytext=(20, -175),
                arrowprops=dict(arrowstyle="->", color=RED), color=RED, fontsize=9)
    ax.set_xlim(-200, 200); ax.set_ylim(-200, 200)
    ax.set_xlabel("TX frequency offset set on the Pluto (kHz)")
    ax.set_ylabel("offset estimated by the receiver (kHz)")
    ax.set_title("Real carrier offset over the air")
    ax.legend(loc="center left", fontsize=9)
    save(fig, "fig14_pluto_cfo.png")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    fig_sync_length(); fig_delay(); fig_att(); fig_cfo()
    print("written to", os.path.abspath(OUT))
