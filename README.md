# Recetor IEEE 802.11a/g/p em GNU Radio

Recetor OFDM 802.11a/g/p: deteta o preâmbulo (Schmidl & Cox), corrige a CFO, equaliza as 48
subportadoras, descodifica MAC, escreve um `.pcap` com radiotap (abre no Wireshark) e mostra um
painel de estatísticas próprio (tramas/s, SNR, CFO, débito, barras por classe/tipo).

O que interessa para avaliar está em **[`Master/`](Master/)**; a documentação longa (teoria,
medições, decisões) está em [`Master/README_MASTER.md`](Master/README_MASTER.md) e o histórico
em [`Master/CHANGELOG_MASTER.md`](Master/CHANGELOG_MASTER.md).

## Correr em dois minutos

Windows:

```
powershell -ExecutionPolicy Bypass -File Master\setup.ps1    # uma vez (GNU Radio + gravações)
powershell -ExecutionPolicy Bypass -File Master\run.ps1
```

Linux/macOS:

```
bash Master/setup.sh
bash Master/run.sh
```

Ou abrir `Master/master.grc` no GNU Radio Companion e carregar em **Run**.

**Não é preciso hardware nenhum.** O fluxo arranca com a gravação que viaja no repositório
(`Master/recordings/clip_ch6_20msps.bin`, 20 Msps, em ciclo) e escreve o pcap em
`Master/cdig_80211a.pcap`. Para tráfego ao vivo, troca-se para o Pluto no GRC: `D` no `rx_src`,
`E` no `pluto`.

## Porque aparecem `O` (overflow)

O `O` é do **transporte**, não do sinal. O ADC do AD9364 não recebe à taxa do software: é o
software que lhe manda amostrar a 20 Msps, e a partir daí ele produz 20 M amostras por segundo,
sempre. O que não acompanha é o USB — cada amostra sai em `complex64` (8 B), logo 20 Msps =
**160 MB/s**, muito acima do USB 2.0 e dos 426 Mbps do RNDIS. Medido, 5 s por ponto:

| `samp_rate` pedido | entregue | % | débito |
|---|---|---|---|
| 20 Msps | 4,0 Msps | 20 % | 32,3 MB/s |
| 10 Msps | 4,0 Msps | 40 % | 31,9 MB/s |
| 5 Msps | 4,1 Msps | 82 % | 32,8 MB/s |

O teto é o mesmo (~4 Msps / ~32 MB/s): pedir 5 Msps cabe no link, pedir 20 Msps manda 5× mais do
que o fio leva e o resto é deitado fora na origem. Como uma trama de 20 MHz precisa de 20 Msps
para ser vista inteira, ao vivo só passam as tramas curtas entre transbordos (40–140 por
execução, medido). Para a demonstração completa usa-se o ficheiro — não depende de link nenhum.

## Mapa da pasta

```
README.md                 este ficheiro
Master/
  master.grc              o fluxo (fonte de verdade; abre no GRC)
  master.py               gerado pelo grcc a partir do .grc (não editar)
  master_pcap_stats.py    módulo do bloco custom (pcap + janela de estatísticas)
  README_MASTER.md        teoria, parametros, medidas, limitacoes
  CHANGELOG_MASTER.md     versoes v1..v38
  setup.ps1 / setup.sh    instala tudo e aponta o input_file
  run.ps1 / run.sh        grcc + python master.py
  recordings/             IQ 20 Msps (só o clip de 12 MB vai no git)
  tools/                  utilitários (point_input.py, janela_foto.py, ...)
  cdig_80211a.pcap        saída de cada corrida (não versionado)
  Week_01 .. Week_08      trabalho semanal e materiais de apoio
  arquivo/                PDFs de referência e material antigo (fora do git)
```

## Critérios de avaliação — onde está cada coisa

| Critério | Onde / como se demonstra |
|---|---|
| **Funciona a partir dos ficheiros disponibilizados** | `Master/run.ps1` (ou `Run` no GRC) arranca com `recordings/clip_ch6_20msps.bin`, sem hardware: 163 tramas em 15 s |
| **Pacotes over the air** | grupo **Pluto** no `master.grc` (`D` no `rx_src`, `E` no `pluto`), ganho no slider `Ganho Pluto (dB)` (−3…71 dB); limitação do USB explicada acima |
| **Real time** | `throttle` a 20 Msps; 18 s de relógio para 18 s de sinal; os sliders respondem a quente |
| **Variação de parâmetros — threshold** | slider `Threshold` (0,30–0,90), tabela de varredura no README_MASTER |
| **Variação de parâmetros — janela** | slider `Janela S&C (N_win)` (16–96), reconstrói os taps dos FIR; medido 16 → 0 tramas, 48 → melhor ponto |
| **Variação de parâmetros — ganho** | slider `Ganho RX (×100)` → `gain_rx.set_k(100*gain)` (1 → 100, 5 → 500); deteção invariante (medido) |
| **Tentativa de implementação de novo bloco** | `Master/master_pcap_stats.py` — bloco `epy_block` que escreve o pcap (radiotap de 17 B) e abre a janela «802.11a/g/p statistics» |
| **Extras** | pcap com radiotap legível no Wireshark (`linktype 127`), socket TCP 52001, `wireshark_live.py`, painel de 4 cartões + barras por classe/tipo |
| **Profundidade teórica** | `README_MASTER.md`: Schmidl & Cox (eq. 1 e 2), `c[n]` normalizado, sync longo, equalização, radiotap |
| **Análise de resultados** | tabelas de tramas/SNR por gravação, varreduras de `N_win`/`threshold`/ganho, saturação medida |
| **Estrutura Wiki** | este `README.md` + `Master/README_MASTER.md` + `recordings/README.md` |
| **Github / Version control** | histórico em `Master/CHANGELOG_MASTER.md` (v1…v38) e commits no repositório |
| **Problem solving** | overflow do USB quantificado, saturação do ADC explicada, fecho seguro da janela, pcap em Python em vez do `foo.wireshark_connector` |
