#!/usr/bin/env bash
# Setup do recetor (Linux/macOS) - instala tudo e deixa o master a funcionar
#
#   bash Master/setup.sh
#
# Faz o mesmo que o setup.ps1: conda/radioconda, gnuradio 3.10 + gr-ieee802-11 +
# gr-foo, um ficheiro de amostras em recordings/ e o input_file do master.grc.

set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "== master 802.11a/g/p - setup =="
echo "pasta: $here"

find_conda() {
    for c in "$HOME/radioconda/bin/conda" "$HOME/miniconda3/bin/conda" "$HOME/anaconda3/bin/conda"; do
        [ -x "$c" ] && { echo "$c"; return; }
    done
    command -v conda 2>/dev/null || true
}

conda="$(find_conda)"
if [ -n "$conda" ]; then
    echo "conda: $conda"
else
    echo "conda nao encontrado - a descarregar radioconda..."
    api="https://api.github.com/repos/radioconda/radioconda-installer/releases/latest"
    url="$(curl -fsSL "$api" | grep -o 'https://[^"]*Linux-x86_64\.sh' | head -n1)"
    [ -n "$url" ] || { echo "erro: nao encontrei o instalador radioconda"; exit 1; }
    tmp="$(mktemp -d)/radioconda.sh"
    echo "  a descarregar (pode ser ~650 MB)"
    curl -fL "$url" -o "$tmp"
    bash "$tmp" -b -p "$HOME/radioconda"
    conda="$HOME/radioconda/bin/conda"
fi

python="$(dirname "$conda")/python"
[ -x "$python" ] || python="$HOME/radioconda/bin/python"

need=1
if [ -x "$python" ] && "$python" -c "import gnuradio, ieee802_11, foo" 2>/dev/null; then
    need=0
    echo "dependencias ja instaladas."
fi
if [ "$need" = "1" ]; then
    echo "a instalar gnuradio + gr-ieee802-11 + gr-foo..."
    "$conda" install -y -c conda-forge -c ryanvolz "gnuradio=3.10" gnuradio-ieee802_11 gnuradio-foo
    "$python" -c "import gnuradio, ieee802_11, foo"
fi

rec="$here/recordings"
clip="$rec/clip_ch6_20msps.bin"
if [ ! -f "$clip" ]; then
    mkdir -p "$rec"
    zip="$(ls "$HOME/Downloads"/Wifi_Project_Baseband_recordings*.zip 2>/dev/null | head -n1 || true)"
    if [ -n "$zip" ]; then
        echo "a extrair $(basename "$zip") (3.7 GB descomprimidos)..."
        unzip -o -q "$zip" -d "$rec"
        sample="$rec/Wifi_Project_Baseband_recordings/Sample2_20MHz_Channel6.bin"
        if [ -f "$sample" ]; then
            echo "a cortar um clip de 12 MB a partir da amostra 3e6..."
            dd if="$sample" of="$clip" bs=1000000 skip=24 count=12 status=none
        fi
    else
        echo "aviso: nao encontrei o zip das gravacoes; o master fica sem ficheiro de entrada"
    fi
fi

if [ -f "$clip" ]; then
    echo "amostras: $clip"
    "$python" "$here/tools/point_input.py" "$clip"
else
    echo "sem ficheiro de amostras: edita o bloco input_file no master.grc"
fi

echo
echo "pronto. Para correr: bash \"$here/run.sh\"    (ou abrir master.grc no GNU Radio Companion)"
