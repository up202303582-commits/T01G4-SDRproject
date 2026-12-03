# Master — recetor 802.11a/g/p com três fontes (simulado, ficheiro IQ, Pluto)

Recetor OFDM 802.11a/g/p em GNU Radio. Tem **três fontes ligadas ao mesmo fluxo** e arranca
**out of the box** na fonte simulada (TX 802.11a interno): sem ficheiros, hardware nem
transmissor, é só `Run`. Para tráfego real troca-se para o grupo **ficheiro** (IQ gravado a
20 Msps) ou **Pluto**. Em qualquer dos casos o recetor deteta, equaliza, descodifica, mostra
três gráficos e escreve um `.pcap`.

```
simulado: msg_strobe ─► mac ─► OFDM ─► channel ─┐
ficheiro: rx_src ─► gain_rx ────────────────────┼─► throttle ─┬─► |rx| (tempo)
Pluto:    pluto ────────────────────────────────┘              ├─► c[n] (Schmidl & Cox)
                                                               │      └─► sync_short ─► sync_long ─► FFT ─► eq ─┬─► constelação
                                                               └──────────────────────────────────────────────┴─► decode ─► parse ─┬─► pcap
                                                                                                                                  └─► socket 52001
```

## Arranque out of the box

O `master.py` imprime três linhas no arranque:

```
entrada (ficheiro): C:\...\Master\recordings\clip_ch6_20msps.bin
fonte: simulado (TX interno)
pcap: C:\...\Master\cdig_80211a.pcap
```

A primeira diz que ficheiro o grupo **ficheiro** usaria (e avisa se não existe), a segunda qual
das três fontes está ativa, a terceira onde o Wireshark deve abrir. O `master.py` muda para a
própria pasta no arranque, por isso os caminhos relativos (`recordings/…`, o pcap) resolvem
sempre no mesmo sítio — venha o `Run` do GRC, do `run.ps1` ou de `python Master/master.py`.

## Instalação (máquina nova)

Windows:

```
powershell -ExecutionPolicy Bypass -File Master\setup.ps1
```

Linux/macOS:

```
bash Master/setup.sh
```

O script faz tudo: encontra o `conda` (ou descarrega e instala o **radioconda**), garante
`gnuradio 3.10` + `gnuradio-ieee802_11` + `gnuradio-foo`, extrai as gravações se encontrar
`Wifi_Project_Baseband_recordings*.zip` nos Downloads, corta um clip de 12 MB para
`Master/recordings/` e garante que o `input_file` lá aponta (com caminho **relativo**, para o
`.grc` não ficar preso a uma máquina). Se já tiver tudo instalado, não
instala nada — pode correr-se as vezes que forem precisas.

## Correr

```
powershell -ExecutionPolicy Bypass -File Master\run.ps1      # Windows
bash Master/run.sh                                           # Linux/macOS
```

ou abrir `master.grc` no GNU Radio Companion e carregar em **Run**. As três janelas de
gráficos aparecem no painel; a consola imprime, por trama, `snr` e `frequency offset`.

## Os três parâmetros obrigatórios

| Controlo | O que é | Efeito | Aplica |
|---|---|---|---|
| **Janela S&C (N_win)** | janela dos filtros FIR de `a[n]` e `p[n]` (eq. 1 e 2 de Schmidl & Cox) | 16 → métrica nervosa, deteta ruído; 48 (valor de referência) → patamar limpo; 128 → métrica lenta, atrasa a deteção | **em tempo real** |
| **Threshold** | limiar de `c[n]` para abrir a janela de deteção (`min_plateau + 1` amostras acima) | baixo (0,3) → deteta mais, incluindo falsos; alto (0,9) → só os STS fortes passam; acima do teto `N_win/(N_win+16)` nunca dispara | **em tempo real** |
| **Ganho RX** | multiplica as amostras gravadas (aqui vêm com amplitude ~10⁻³); o bloco do grupo ficheiro aplica `100 × ganho`, por isso o valor 1 já dá o ganho 100 | só muda a escala do sinal: 1 → `\|rx\|` ≈ 1; 10 → satura o gráfico; não altera a descodificação (o detetor é normalizado) | **em tempo real** |

Os três são **sliders a quente**. Mexer em `N_win` reconstrói os taps dos dois FIR (`set_taps`), mexer no `threshold` faz `set_k` no `c_escala` e o ganho é um `multiply_const` (`set_k`); medido no fluxo a correr, cada um destes callbacks bloqueia o bloco menos de 0,01 s, por isso a GUI continua a responder. O `sync_short` não tem *setter* de threshold: fica em 0,5 e o `c_escala` multiplica `c[n]` por `0,5/threshold`, que dá exactamente `c[n] > threshold`. O único que custa é `N_win` (reconstrói a história dos FIR): mudá-lo com tráfego denso nota-se na taxa de tramas durante um instante.

## Entrada: `input_file`

Bloco `input_file` (variável do GRC). Formato: **complex64, 20 Msps, sem cabeçalho**.

```
python Master/tools/point_input.py C:/dados/Sample1_20MHz_Channel36.bin
```

Gravações em `Master/recordings/` (3,6 GB — ficam no disco, **não** vão para o git, ver `.gitignore`). O clip de
12 MB é cortado pelo `setup` a partir do zip das gravações; sem clip, o grupo **simulado** continua a
arrancar (é o que está ativo por omissão):

| Ficheiro | Canal | `freq` a pôr na variável | Duração a 20 Msps |
|---|---|---|---|
| `clip_ch6_20msps.bin` (12 MB, por omissão) | 6 (2,4 GHz) | 2437e6 | 0,075 s em ciclo |
| `Sample1_20MHz_Channel36.bin` | 36 (5 GHz) | 5180e6 | 10 s |
| `Sample2_20MHz_Channel6.bin` | 6 (2,4 GHz) | 2437e6 | 10 s |
| `Sample3_20MHz_Channel100.bin` | 100 (5 GHz) | 5500e6 | 3,5 s |

`freq` só alimenta os metadados/radiotap do pcap; não afeta a descodificação. O bloco
`rx_src` tem `offset` e `length` em **amostras** (úteis para varrer uma gravação longa sem
a carregar toda) e `repeat: True`, pelo que o clip de 12 MB corre em ciclo.

## Fonte: ficheiro **ou** Pluto

Há **um só** `master.grc` com três grupos de fonte, todos já ligados ao mesmo `throttle`:
só um está ativo de cada vez, e trocar é `D` (desativar o grupo atual) + `E` (ativar o
pretendido) no GRC, sem voltar a ligar fios.

| Grupo | Blocos | Fonte | Quando |
|---|---|---|---|
| **simulado** (ativo por omissão) | `msg_strobe` → `mac_tx` → `mapper` → OFDM → `channel` (13 blocos) | TX sintetizado no próprio GRC | arranca em qualquer máquina, sem ficheiros nem hardware |
| **ficheiro** | `rx_src` + `gain_rx` | `File Source` complex64, 20 Msps, `repeat: True` | leituras reais |
| **Pluto** | `pluto` + `pluto_gain` | `PlutoSDR Source` fc32, 20 Msps | Pluto ligado por USB/Ethernet |

Com o grupo **ficheiro**, o `throttle` impõe 20 Msps de tempo de parede e o `gain_rx`
multiplica as amostras gravadas (amplitude ~10⁻³, daí o valor 100). Com o grupo **Pluto** o
`throttle` deixa de ser o limite (o hardware impõe a cadência) e o ganho digital passa a 1 — o
Pluto entrega amostras a escala inteira e tem AGC próprio. O `master_pluto.grc` e o
`tools/make_pluto.py` da v16 foram removidos: a fonte Pluto está dentro do master. Detalhes de
ligação, ganhos e armadilhas: [`../Semana_07/README_Semana07.md`](../Semana_07/README_Semana07.md).

## Saídas

- **RX - |sinal recebido|**: envelope do sinal; as tags `packet_len`/`psdu_len`/`encoding` aparecem agarradas a cada trama.
- **c[n]**: métrica normalizada de Schmidl & Cox, com a linha tracejada no valor do `threshold`.
- **Constelação pós-equalizer**: 48 subportadoras de dados por símbolo OFDM.
- **`Master/cdig_80211a.pcap`**: abrir no Wireshark. O `master.py` imprime no arranque o
  caminho absoluto do ficheiro (`pcap: ...`), que é o que se abre — o caminho é relativo ao
  diretório de trabalho. Filtro: `wlan.fc.type_subtype == 0x20` (*Data*). As tramas levam
  cabeçalho LLC/SNAP (OUI `00:00:00`, EtherType `0x88b5` de uso experimental) e 10–100 B de
  payload de teste (`0x41`), por isso o Wireshark mostra `wlan → llc → snap`.
  Não é preciso script nenhum: o `file_sink` está *unbuffered*, por isso basta abrir o ficheiro e
  fazer **View → Reload** (`Ctrl+R`) para ver as tramas chegadas desde a última leitura. O
  `wireshark_live.py` só automatiza esse *reload* (e avisa quando o fluxo reiniciou e truncou o
  ficheiro); sem ele, reabre-se o pcap a cada `Run`.
- **Socket TCP `127.0.0.1:52001`**: PDUs em bruto; é preciso um cliente (`nc 127.0.0.1 52001`).

## Bloco customizado `rx_stats`

`epy_block` (Python dentro do `.grc`; o GRC extrai-o para `Master/master_rx_stats.py`) que
transforma tags e mensagens nos quatro números do painel: **Detetadas** (tags `wifi_start` à
saída do `sync_short`), **Descodificadas** (mensagens do `decode` com FCS ok), **PDR** (%, na
mesma janela) e **Tramas/s**. Entra o fluxo do `sync_short` (serve de relógio e traz as tags) e
a mensagem `decoded`; saem quatro floats para o `stats_sink`.

| Parâmetro | Por omissão | O que é |
|---|---|---|
| `janela_s` | `10.0` | comprimento da janela deslizante, em segundos |
| `decim` | `20000` | amostras por chamada de `work` (1 kHz a 20 Msps: não pesa) |
| `tag_key` | `wifi_start` | tag contada como deteção (serve para qualquer detetor) |

A contagem usa `time.monotonic()` e a taxa divide pelo tempo **realmente decorrido**: ao fim de
2 s o número já é verdadeiro, não espera que a janela de 10 s encha.

## Resultados medidos (15 s de execução, `Master/recordings/`)

| Entrada | Tramas em 15 s (FIR) | Antes (médias móveis) |
|---|---|---|
| `clip_ch6_20msps.bin` (12 MB, em ciclo) | 74 | 77–82 |
| `Sample1_20MHz_Channel36.bin` | **635** | 837 |
| `Sample2_20MHz_Channel6.bin` | **35** | 65 |
| `Sample3_20MHz_Channel100.bin` | **767** | 1109 |

As três gravações completas passam sem uma única excepção; o canal 6 é o mais fraco (tráfego
escasso na captura), os canais 36 e 100 são tráfego denso.

**Porque os números desceram.** A contagem é feita em tempo de parede: com os dois FIR a cadeia processa ~77 % das amostras que processava com as médias móveis (clip: 145 contra 188 tramas em 24 s, 59 contra 77 em 12 s). Não se perde uma deteção sequer — a 5 Msps as duas versões contam o mesmo — perde-se velocidade, e a 20 Msps o throttle deixa de ser o limite e passa a ser o processamento. Num Pluto em tempo real isto significa margem mais curta; baixar a `samplerate` para 10e6 recupera-a (com o custo do lag de 16 já documentado).

Contagem: o painel **Estatísticas RX** (bloco `rx_stats`, janela deslizante de 10 s) mostra
detetadas, descodificadas, PDR e tramas/s a cada 0,5 s; para o total de uma corrida,
`grep -c "pdu length"` na consola ou o número de pacotes do pcap.

## Verificação face ao paper (Schmidl & Cox)

A cadeia implementa as eq. (1)–(3) do paper com o STS do 802.11 (período 16 amostras = 0,8 µs a 20 Msps):

| Paper | No fluxo |
|---|---|
| $P(d)=\sum_{m=0}^{L-1} r^*(d+m)\,r(d+m+L)$ | `d16` + `conj` + `mult` (lag 16) + `fir_c` (FIR de `N_win` taps `1/N_win`) |
| $R(d)=\sum_{m=0}^{L-1}\lvert r(d+m+L)\rvert^2$ | `mag2` + `fir_p` (FIR de `N_win+16` taps `1/(N_win+16)`) |
| $M(d)=\lvert P(d)\rvert^2/R(d)^2$ | `mag_c` + `div` → $c[n]=\lvert a[n]\rvert/p[n]$ |
| patamar de $M(d)$ | `sync_short` com `threshold` + `min_plateau` |

**Filtro do paper, não média móvel.** As duas somas deslizantes são `filter.fir_filter_ccf` e `filter.fir_filter_fff` com taps rectangulares (`nwin*[1.0/nwin]` e `(nwin+16)*[1.0/(nwin+16)]`), que é o bloco usado no fluxograma do artigo. A matemática é a de uma média móvel de `N` amostras (mesmo atraso de grupo, `(N-1)/2`): a 5 Msps, onde nenhuma das versões está limitada pela CPU, o FIR e a média móvel dão exactamente as mesmas tramas e o mesmo SNR (clip 63/63 tramas em 20 s, 9,8982 vs 9,8988 dB; canal 6 28/28, 8,75228 dB nos dois). O que muda é o custo: dois FIR de 48 e 64 taps por amostra são ~25 % mais pesados que a soma deslizante O(1) do `moving_average` (ver “Resultados medidos”).

**Porque `N_win+16` em `p[n]`.** O produto usa amostras desfasadas de 16, por isso a janela de potência cobre as duas pontas: garante $\lvert a\rvert\le\sqrt{P\,(d)P\,(d+16)}$ para as duas janelas de `N_win`. Custa um desalinhamento de 8 amostras entre os dois ramos (o FIR de 48 atrasa 23,5 amostras, o de 64 atrasa 31,5).

**Teto: 1, não 0,75.** As duas somas são **médias** (taps `1/N`), logo para o STS — módulo constante e periódico de 16 — $\lvert a\rvert\to A$ e $p\to A$: **$c\to1$**, que é o máximo de Cauchy–Schwarz quando as duas janelas de 48 amostras vêem o mesmo sinal. Versões anteriores deste documento diziam $N_{win}/(N_{win}+16)=0{,}75$; isso compara uma soma de 48 amostras com uma média de 64, e não é o que estes dois FIR fazem. Medido com um `file_sink` na saída de `c[n]`: demo sintética **p99 = 0,997** (máx 1,009), clip no master **p99 = 0,915**, p95 0,53, mediana 0,13, máx **1,022** — o ligeiro excesso vem de a janela de 64 amostras poder cair sobre menos potência nas bordas da trama.

**Janela útil do `threshold` (medida no clip, 15 s cada, 2026-12):**

| threshold | 0,30 | 0,40 | **0,56** | 0,70 | 0,80 | 0,90 |
|---|---|---|---|---|---|---|
| tramas | 0 | 51 | **75** | 67 | 73 | 82 |

Acima de 0,75 **deteta** — o que limita é o limiar a cair abaixo do ruído (~0,35) e o patamar real do clip (~0,9), não um teto em 0,75.

Abaixo de ~0,35 o `c[n]` do ruído está quase sempre acima do limiar e o detetor de patamar nunca vê uma subida; acima de ~0,72 nunca há patamar. **0,56 é o melhor ponto medido.**

**Diferenças assumidas face ao paper (conscientes):** (i) o paper usa $\lvert P\rvert^2/R^2$, aqui $\lvert P\rvert/R$ — transformação monótona, a decisão pelo limiar é a mesma; (ii) o paper procura o máximo do patamar, aqui usa-se limiar + `min_plateau`, que é o que o `gr-ieee802-11` oferece; (iii) o CFO fino não vem da fase entre as duas metades (paper), vem dos 2 LTF (`sync_long`) e depois dos 4 pilotos (`frame_equalizer`) — mais preciso em 802.11.

**Guarda numérica.** Em silêncio $p\to0$ e a divisão dava `Inf`/`NaN` (o `c[n]` saía do eixo). Foi acrescentado `p_eps` (+1e-9) antes do divisor: o gráfico deixa de ter picos `Inf`/`NaN` (não garante $c\le1$ — nas bordas da trama mede-se 1,02, ver "Teto").

## Blocos customizados que fariam sentido (não implementados)

| Bloco | Para quê | Substitui | Esforço |
|---|---|---|---|
| `sc_detector` | métrica de S&C com `set_window()`/`set_threshold()` **a quente**, saída `c[n]` + tag de deteção | `d16`+`conj`+`mult`+`fir_c`+`mag_c`+`mag2`+`fir_p`+`div`+`sync_short` (9 blocos) | médio (Python, ~80 linhas) |
| ~~`frame_counter`~~ | resolvido: é o `rx_stats` (secção acima) | — | — |
| `pcap_writer` | escrever o pcap sem `gr-foo`, com nome configurável | `foo_wireshark_connector` | baixo/médio |
| `rx_source` | fonte única: ficheiro, lista de ficheiros ou SDR, com escala automática | `rx_src` + `gain_rx` | baixo |
| `snr_csv` | escrever `snr`, `encoding`, `freq offset` por trama num CSV | nada (as tabelas do guião fazem-se à mão) | baixo |
| `csi_plot` | gráfico de $\lvert H(f)\rvert$ a partir do campo `csi` das mensagens | nada | médio |

O `sc_detector` é o único que muda a cadeia do guião — os restantes são instrumentação em volta dela.

## Limitações conhecidas

- O caminho da demo/do master Pluto foi **compilado** (rc = 0) mas não executado em hardware nesta máquina; a execução com o Pluto tem de ser feita com o dispositivo ligado.

- **Fechar a janela.** O `main()` que o GRC 3.10.12 gera para `qt_gui` acaba em `qapp.exec_()`
  sem `stop()`/`wait()`; fechar a janela deixava o processo com as threads do flowgraph vivas
  (e o *Run* do GRC preso). O `snippet` `fecho_seguro` está ligado ao evento *Close* da janela e
  ao `aboutToQuit`: esconde a janela, faz `stop`/`wait` num fio e termina com código 0; um
  `Timer` de 2 s garante a saída mesmo que o `stop` prenda, sem escrever ficheiros nem mensagens.

- **Filtro de S&C mais pesado.** Os dois FIR (48 e 64 taps) custam ~25 % de débito a 20 Msps nesta máquina; a métrica é idêntica à de uma média móvel.
- **Janela e threshold só no arranque** (ver acima); o ganho é tempo real.
- A constelação mostra **tráfego real**: mistura BPSK/QPSK/QAM de várias tramas, por isso é
  uma nuvem e não dois ou quatro pontos limpos como na simulação.
- `payload`/`MCS`/ruído deixaram de existir como controlos: agora vêm do ficheiro.
- Gravações com `Sample3` (canal 100) podem ter menos tráfego; nesse caso ajustar `offset`.

Ver `CHANGELOG_MASTER.md` para o histórico (v20 = esta versão).
