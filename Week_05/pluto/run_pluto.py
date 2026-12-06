import os
"""Week 3 / Week 4 experiments on the PlutoSDR, run one after the other automatically.

Usage (Radioconda Prompt, Pluto plugged in with both antennas):
    cd C:\\Users\\youss\\Desktop\\PLUTO
    python run_pluto.py W4          # all Week 4 parts (about 25 min)
    python run_pluto.py E2 E3       # only some parts
    python run_pluto.py W3          # Week 3 parts

Each run: a temporary copy of demo_s5_pluto.py with that run's settings is started for
RUN_SECONDS and stopped; runs/<name>.log and runs/<name>.pcap are kept.
demo_s5_pluto.py itself is never changed. progress.txt shows where it is.
"""
import re
import shutil
import subprocess
import sys
import time

RUN_SECONDS = int(os.environ.get("RUN_SECONDS", "40"))
BASE = dict(cfo_hz=0, sync_length=320, delay_offset=0, res_hz=0, tx_att=20, encoding=0, payload_len=100, sfo_ppm=0)

PARTS = {
    # Week 4 Exp 1 + 5: signal strength (TX attenuation) instead of the simulated noise
    "E1": [("P4_att%d" % a, dict(tx_att=a)) for a in (10, 20, 40, 55, 65, 75)],
    # Week 4 Exp 2: search window
    "E2": [("P4_sl%d" % s, dict(sync_length=s)) for s in (160, 192, 208, 217, 220, 224, 240, 480)],
    # Week 4 Exp 3: alignment offset tau, BPSK
    "E3": [("P4_d%s" % (("m%d" % -t) if t < 0 else ("p%d" % t)), dict(delay_offset=t))
           for t in (-16, -8, -4, -2, -1, 1, 2, 4, 8, 12, 16, 20, 24)],
    # Week 4 Exp 3: 64QAM 3/4 column
    "E3Q": [("P4_Q%s" % (("m%d" % -t) if t < 0 else ("p%d" % t)), dict(delay_offset=t, encoding=7))
            for t in (0, -1, 2, 12)],
    # Week 4 Exp 4 / Week 3: coarse vs fine estimate with a real carrier offset (TX LO shifted)
    "E4": [("P4_cfo%dk" % (c // 1000) if c >= 0 else "P4_cfom%dk" % (-c // 1000), dict(cfo_hz=c))
           for c in (0, 20000, 50000, 100000, -100000, 140000, 170000)],
}
PARTS["SL160"] = [("P4_sl%d" % s, dict(sync_length=s)) for s in (160, 192, 208, 217, 480)]
PARTS["SHOTS"] = [("P4s_d0", dict()), ("P4s_dm2", dict(delay_offset=-2)), ("P4s_dp8", dict(delay_offset=8)),
                  ("P4s_dp20", dict(delay_offset=20)), ("P4s_Q0", dict(encoding=7)),
                  ("P4s_cfo100k", dict(cfo_hz=100000)), ("P4s_cfo170k", dict(cfo_hz=170000))]
PARTS["SHOTS2"] = [("P4s2_dp8", dict(delay_offset=8)), ("P4s2_dp20", dict(delay_offset=20)), ("P4s2_Q0", dict(encoding=7))]
GROUPS = {"W4": ["E1", "E2", "E3", "E3Q", "E4"], "W3": ["E4", "E2"], "REDO": ["E1", "SL160", "SHOTS"]}


# ---------------- Week 5 on the Pluto ----------------
PARTS["W5E0"] = [("P5_base", dict()), ("P5_base1000", dict(payload_len=1000))]
PARTS["W5E1"] = [("P5_r%d" % f if f >= 0 else "P5_rm%d" % -f, dict(res_hz=f))
                 for f in (200, 500, 1000, 2000, 5000, 10000, 20000, -2000)]
PARTS["W5E3"] = [("P5_att%d_r2000" % a, dict(tx_att=a, res_hz=2000)) for a in (30, 40, 45)] + \
                [("P5_att40_r0", dict(tx_att=40))]
PARTS["W5E4"] = [("P5_s%d" % p, dict(sfo_ppm=p)) for p in (20, 50, 100, 200)] + \
                [("P5_s20c", dict(sfo_ppm=20, cfo_hz=48740))] + \
                [("P5_s%dcn" % p, dict(sfo_ppm=p, cfo_hz=-round(p * 2437))) for p in (20, 50, 100, 200)]
GROUPS["W5"] = ["W5E0", "W5E1", "W5E3", "W5E4"]


def make_script(settings):
    src = open("demo_s5_pluto.py", encoding="utf-8").read()
    for k, v in settings.items():
        src, n = re.subn(r"(self\.%s = %s = )[-\d.e]+" % (k, k), r"\g<1>%s" % v, src, count=1)
        if n != 1:
            sys.exit("could not set %s in demo_s5_pluto.py" % k)
    open("run_tmp.py", "w", encoding="utf-8").write(src)


def main():
    names = []
    for a in sys.argv[1:] or ["W4"]:
        names += GROUPS.get(a, [a])
    runs = [r for part in names for r in PARTS[part]]
    for i, (name, change) in enumerate(runs, 1):
        settings = dict(BASE, **change)
        make_script(settings)
        msg = "%d/%d %-12s %s" % (i, len(runs), name, change)
        print(msg, flush=True)
        open("progress.txt", "w").write(msg + "\n")
        with open("runs\\%s.log" % name, "w") as log:
            p = subprocess.Popen([sys.executable, "-u", "run_tmp.py"], stdout=log,
                                 stderr=subprocess.STDOUT)
            time.sleep(RUN_SECONDS)
            p.terminate()
            try:
                p.wait(timeout=20)
            except subprocess.TimeoutExpired:
                p.kill()
        time.sleep(3)
        try:
            shutil.copy("cdig_80211a.pcap", "runs\\%s.pcap" % name)
        except OSError as e:
            print("  pcap not copied:", e)
    open("progress.txt", "w").write("done\n")
    print("done")


if __name__ == "__main__":
    main()
