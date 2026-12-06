#!/usr/bin/env bash
# Gera e corre o master a partir do master.grc
#
#   bash Master/run.sh
#
# Gera Master/master.py e corre-o. A consola mostra o campo snr de cada trama; o pcap
# (Master/cdig_80211a.pcap) e o socket 52001 ficam a funcionar enquanto o fluxo correr.

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

find_tool() {
    for c in "$HOME/radioconda/bin/$1" "$HOME/miniconda3/bin/$1"; do
        [ -x "$c" ] && { echo "$c"; return; }
    done
    command -v "$1" 2>/dev/null || true
}

grcc="$(find_tool grcc)"
python="$(find_tool python)"

if [ -z "$grcc" ] || [ -z "$python" ]; then
    echo "GNU Radio nao encontrado. Corre primeiro: bash \"$here/setup.sh\"" >&2
    exit 1
fi

cd "$here"
"$grcc" -o "$here" "$here/master.grc"
"$python" -u "$here/master.py"
