"""Aponta o input_file do master.grc para um ficheiro de amostras.

Uso:  python tools/point_input.py recordings/clip_ch6_20msps.bin
      python tools/point_input.py C:/dados/Sample2_20MHz_Channel6.bin

O master.grc le IQ complex64 (float32 I,Q intercalado) a 20 Msps. Um ficheiro
dentro de Master/ fica com caminho relativo (o .grc nao fica preso a uma maquina);
um ficheiro de fora fica absoluto.
"""

import os
import re
import sys


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    here = os.path.dirname(os.path.abspath(__file__))
    grc = os.path.join(os.path.dirname(here), "master.grc")
    path = os.path.abspath(sys.argv[1]).replace("\\", "/")
    if not os.path.exists(path):
        print("aviso: %s nao existe (o .grc fica a apontar para la de qualquer forma)" % path)
    try:
        rel = os.path.relpath(path, os.path.dirname(grc)).replace("\\", "/")
    except ValueError:          # outra unidade em Windows
        rel = ".."
    value = path if rel.startswith("..") else rel

    with open(grc, encoding="utf-8") as fh:
        txt = fh.read()
    m = re.search(r"(?ms)^- name: input_file\n.*?(?=^- name: )", txt)
    if not m:
        print("erro: bloco input_file nao encontrado em %s" % grc)
        return 2
    seg = re.sub(r"(?m)^    value: .*$", "    value: '\"%s\"'" % value, m.group(0))
    if seg == m.group(0):
        print("input_file ja aponta para %s" % value)
        return 0
    txt = txt.replace(m.group(0), seg)
    with open(grc, "w", encoding="utf-8") as fh:
        fh.write(txt)
    print("input_file -> %s" % value)
    return 0


if __name__ == "__main__":
    sys.exit(main())
