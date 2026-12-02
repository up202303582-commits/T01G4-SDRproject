#!/usr/bin/env python3
"""Desenha os graficos da Semana 6 a partir dos TEUS numeros.

  python3 grafico_pdr.py pdr.csv                    -> week6_pdr_snr.png
      pdr.csv:  mcs,snr_db,enviadas,descodificadas
                (mcs = 0..7, como o chooser 'encoding'; uma linha por ponto)
  python3 grafico_pdr.py --threshold threshold.csv  -> week6_threshold.png
      threshold.csv: threshold,detecoes,descodificadas
"""
import sys, csv
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt

NOMES = ['BPSK 1/2 (6)', 'BPSK 3/4 (9)', 'QPSK 1/2 (12)', 'QPSK 3/4 (18)',
         '16-QAM 1/2 (24)', '16-QAM 3/4 (36)', '64-QAM 2/3 (48)', '64-QAM 3/4 (54)']
MARC = 'osD^v<>p'

def ler(f):
    with open(f) as fh:
        return [r for r in csv.DictReader(fh)]

if len(sys.argv) > 2 and sys.argv[1] == '--threshold':
    r = sorted(ler(sys.argv[2]), key=lambda x: float(x['threshold']))
    t = [float(x['threshold']) for x in r]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(t, [int(x['detecoes']) for x in r], 'o-', label='Sync Short detections')
    ax.plot(t, [int(x['descodificadas']) for x in r], 's-', label='Decoded frames (FCS OK)')
    ax.axvline(0.75, color='gray', ls=':', lw=1)
    ax.text(0.752, ax.get_ylim()[1] * 0.9, '48/64 = 0.75', fontsize=8)
    ax.set_xlabel('Threshold'); ax.set_ylabel('Count'); ax.set_yscale('log')
    ax.set_title('Real recording (channel 100): effect of the Sync Short threshold')
    ax.grid(alpha=0.3); ax.legend(fontsize=8)
    fig.tight_layout(); fig.savefig('week6_threshold.png', dpi=150)
    print('gravado week6_threshold.png')
else:
    r = ler(sys.argv[1])
    fig, ax = plt.subplots(figsize=(7, 4))
    for m in sorted({int(x['mcs']) for x in r}):
        ac = {}  # soma pontos repetidos (mesmo mcs e snr)
        for x in r:
            if int(x['mcs']) == m:
                e, d = ac.get(float(x['snr_db']), (0, 0))
                ac[float(x['snr_db'])] = (e + int(x['enviadas']), d + int(x['descodificadas']))
        snr = sorted(ac)
        # a janela de 10 s pode apanhar 1 frame a mais nas descodificadas: limita a 1
        pdr = [min(1.0, ac[s][1] / max(1, ac[s][0])) for s in snr]
        ax.plot(snr, pdr, MARC[m] + '-', label=NOMES[m])
    ax.set_xlabel('SNR (dB)'); ax.set_ylabel('Frame delivery ratio')
    ax.set_ylim(-0.03, 1.03); ax.grid(alpha=0.3); ax.legend(fontsize=7, title='MCS (Mb/s)', title_fontsize=7)
    ax.set_title('Frame delivery ratio vs. SNR (100-byte payload, AWGN)')
    fig.tight_layout(); fig.savefig('week6_pdr_snr.png', dpi=150)
    print('gravado week6_pdr_snr.png')
