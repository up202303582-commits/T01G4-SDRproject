"""Week 8 on the PlutoSDR with the team master (master__4_ -> master_w8.py).

  python run_w8b.py LIVE    -> 200 s live run + Wireshark (for screenshots)  -> runs/W8_live.*
  python run_w8b.py SWEEP   -> all parameter sweeps, RUN_SECONDS each         -> runs/W8_*.log/.pcap
Every decoded frame is printed in the log as:
  W8FRAME <type> <bytes> <snr dB> <cfo Hz> <encoding 0-7> <TA> <RA>
"""
import os, re, shutil, struct, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); os.chdir(HERE)
RUNS = os.path.join(HERE, "runs"); os.makedirs(RUNS, exist_ok=True)
PROG = os.path.join(HERE, "progress.txt")
SECS = int(os.environ.get("RUN_SECONDS", "45"))
LIVE_S = int(os.environ.get("LIVE_SECONDS", "200"))
PCAP = os.path.join(HERE, "cdig_80211a.pcap")


def say(s):
    print(s, flush=True); open(PROG, "w").write(s + "\n")


def wifi():
    out = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, errors="replace").stdout
    open(os.path.join(RUNS, "W8_wifi_info.txt"), "w", encoding="utf-8").write(out)
    m = re.search(r"Channel\s*:\s*(\d+)", out)
    return int(m.group(1)) if m else None


def ch2f(ch):
    return (2407 + 5 * ch) * 1e6 if ch and ch <= 13 else 2.437e9


def make(settings, freq):
    s = open("master_w8.py", encoding="utf-8").read()
    vals = {"freq": freq}; vals.update({k: v for k, v in settings.items() if k != "gainmode"})
    for k, v in vals.items():
        s, n = re.subn(r"(self\.%s = %s = )[^\n]+" % (k, k), r"\g<1>%r" % v, s, count=1)
        if n != 1: print("WARNING: variable not found:", k, flush=True)
    if settings.get("gainmode") == "manual":
        s, n = re.subn(r"'slow_attack'", "'manual'", s)
        if n < 1: print("WARNING: gain mode not found", flush=True)
    open("master_w8_run.py", "w", encoding="utf-8").write(s)


def pcap_count(p):
    if not os.path.exists(p): return 0
    b = open(p, "rb").read(); i = 24; n = 0
    while i + 16 <= len(b):
        L = struct.unpack("<I", b[i + 8:i + 12])[0]; i += 16 + L; n += 1
    return n


def run(name, settings, freq, secs, wireshark=False):
    make(settings, freq)
    if os.path.exists(PCAP):
        try: os.remove(PCAP)
        except OSError: pass
    log = open(os.path.join(RUNS, name + ".log"), "w", encoding="utf-8", errors="replace")
    log.write("# %s %r freq=%.0f secs=%d\n" % (name, settings, freq, secs)); log.flush()
    t0 = time.time()
    p = subprocess.Popen([sys.executable, "-u", "master_w8_run.py"], stdout=log, stderr=subprocess.STDOUT)
    if wireshark:
        time.sleep(12)
        subprocess.Popen([sys.executable, "wireshark_live.py", PCAP])
    while time.time() - t0 < secs:
        time.sleep(1)
    p.terminate()
    try: p.wait(10)
    except subprocess.TimeoutExpired: p.kill()
    log.close(); time.sleep(1)
    if os.path.exists(PCAP): shutil.copy(PCAP, os.path.join(RUNS, name + ".pcap"))
    n = pcap_count(os.path.join(RUNS, name + ".pcap"))
    open(os.path.join(RUNS, "W8_summary.txt"), "a").write("%s %r %d\n" % (name, settings, n))
    return n


SWEEP = ([("W8_base1", {})] +
         [("W8_gm%d" % g, {"gainmode": "manual", "pluto_gain": g}) for g in (20, 40, 60)] +
         [("W8_base2", {})] +
         [("W8_t%02d" % int(t * 100), {"threshold": t}) for t in (0.40, 0.50, 0.65, 0.75)] +
         [("W8_base3", {})] +
         [("W8_n%d" % n, {"nwin": n}) for n in (32, 64, 96)] +
         [("W8_base4", {})] +
         [("W8_mp%d" % m, {"min_plateau": m}) for m in (10, 40)] +
         [("W8_eq%d" % e, {"eq_algo": e}) for e in (1, 2, 3)] +
         [("W8_base5", {})])


SWEEP2 = ([("W8b_base6", {}), ("W8b_gm60", {"gainmode": "manual", "pluto_gain": 60}), ("W8b_t40", {"threshold": 0.40}),
           ("W8b_gm30", {"gainmode": "manual", "pluto_gain": 30}), ("W8b_gm50", {"gainmode": "manual", "pluto_gain": 50}),
           ("W8b_base7", {}), ("W8b_gm40", {"gainmode": "manual", "pluto_gain": 40}), ("W8b_gm20", {"gainmode": "manual", "pluto_gain": 20}),
           ("W8b_t45", {"threshold": 0.45}), ("W8b_base8", {})])


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "LIVE"
    ch = wifi(); f = ch2f(ch)
    say("Wi-Fi channel of this PC: %s -> receiver at %.3f GHz" % (ch, f / 1e9))
    if arg in ("LIVE", "ALL"):
        say("LIVE: %d s with Wireshark on channel %s" % (LIVE_S, ch))
        n = run("W8_live", {}, f, LIVE_S, wireshark=True)
        say("LIVE done: %d frames" % n)
    if arg in ("SWEEP", "ALL", "SWEEP2"):
        L = SWEEP2 if arg == "SWEEP2" else SWEEP
        for i, (name, s) in enumerate(L, 1):
            say("%d/%d %s %r" % (i, len(L), name, s))
            time.sleep(4)
            n = run(name, s, f, SECS)
            open(os.path.join(RUNS, "W8_progress_counts.txt"), "a").write("%s %d\n" % (name, n))
    say("done")


if __name__ == "__main__":
    main()
