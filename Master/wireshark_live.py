#!/usr/bin/env python3
"""Mostra no Wireshark, em tempo real, o pcap que o GNU Radio esta a escrever.

Uso:
  1) arranca o flowgraph (ele cria/limpa cdig_80211a.pcap)
  2) python wireshark_live.py [ficheiro.pcap]
Se reiniciares o flowgraph, fecha o Wireshark e volta a correr este script.
"""
import os
import shutil
import subprocess
import sys
import time

path = sys.argv[1] if len(sys.argv) > 1 else "cdig_80211a.pcap"


def find_wireshark():
    p = shutil.which("wireshark")
    if p:
        return p
    for p in (r"C:\Program Files\Wireshark\Wireshark.exe",
              r"C:\Program Files (x86)\Wireshark\Wireshark.exe",
              "/Applications/Wireshark.app/Contents/MacOS/Wireshark"):
        if os.path.exists(p):
            return p
    sys.exit("Nao encontrei o Wireshark: instala-o ou poe-no no PATH.")


print(f"A espera de {path} (cabecalho pcap = 24 bytes)...")
while not (os.path.exists(path) and os.path.getsize(path) >= 24):
    time.sleep(0.2)

ws = subprocess.Popen([find_wireshark(), "-k", "-i", "-"], stdin=subprocess.PIPE)
print("Wireshark a seguir o ficheiro. Ctrl+C para sair.")
try:
    with open(path, "rb") as f:
        while ws.poll() is None:
            if os.path.getsize(path) < f.tell():
                print("O ficheiro foi recriado (flowgraph reiniciado). Volta a correr o script.")
                break
            data = f.read(65536)
            if data:
                ws.stdin.write(data)
                ws.stdin.flush()
            else:
                time.sleep(0.05)
except (BrokenPipeError, KeyboardInterrupt):
    pass
finally:
    try:
        ws.stdin.close()
    except Exception:
        pass
