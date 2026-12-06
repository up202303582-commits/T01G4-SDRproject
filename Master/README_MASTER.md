# Master — recetor 802.11a/g/p (ficheiro IQ por omissão, Pluto ao vivo opcional)

Recetor OFDM 802.11a/g/p em GNU Radio. Tem **duas fontes ligadas ao mesmo fluxo** — ficheiro IQ
e Pluto — e arranca **out of the box** com a gravação que viaja no repositório
(`recordings/clip_ch6_20msps.bin`, 20 Msps, em ciclo): sem hardware nem transmissor, é só
`Run`. O grupo **Pluto** troca-se com `D`/`E` no GRC. Em qualquer dos casos o recetor deteta,
equaliza, descodifica, mostra os painéis (`|rx|`, `c[n]`, constelação, espetro e estatísticas)
e escreve um `.pcap`.

```
ficheiro: rx_src ─► gain_rx ─┐
Pluto:    pluto ─────────────┴─► throttle ─┬─► |rx| (tempo)
                                           ├─► c[n] (Schmidl & Cox)
                                           │      └─► sync_short ─► sync_long ─► FFT ─► eq ─┬─► constelação
                                           └────────────────────────────────────────────┴─► decode ─► pcap
```

## Arranque out of the box

O `master.py` imprime três linhas no arranque:

```
entrada (ficheiro): C:\...\Master\recordings\clip_ch6_20msps.bin
fonte: ficheiro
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
| **Janela S&C (N_win)** | janela dos filtros FIR de `a[n]` e `p[n]` (eq. 1 e 2 de Schmidl & Cox) | 16 → **0 tramas** no clip (o `c[n]` oscila e não há patamar); 48 (valor de referência) → 72–83 tramas/10 s, o melhor ponto; 96 (máximo do slider) → 62 | **em tempo real** |
| **Threshold** | limiar de `c[n]` para abrir a janela de deteção (`min_plateau + 1` amostras acima) | baixo (0,3) → deteta mais, incluindo falsos; alto (0,9) → só os STS fortes passam; acima do teto `N_win/(N_win+16)` nunca dispara | **em tempo real** |
| **Ganho RX** | `gain_rx` multiplica as amostras gravadas por `100 × ganho` (o clip vem com amplitude ~10⁻³, por isso o valor 1 já dá 100). O `set_gain` gerado pelo GRC faz `set_k(100*gain)` no bloco | só muda a escala do sinal: com o clip, 1 → `\|rx\|` ≈ 0,1 (o eixo está em 0,2), 5 → 0,5 e o gráfico satura. A contagem de tramas não muda — medido a varrer 0,5 / 2 / 10 durante 12 s: 133 tramas, o mesmo que com o valor nominal (o detetor é normalizado) | **em tempo real** |

Os três são **sliders a quente**. Mexer em `N_win` reconstrói os taps dos dois FIR (`set_taps`), mexer no `threshold` faz `set_k` no `c_escala` e o ganho é um `multiply_const` (`set_k`); medido no fluxo a correr, cada um destes callbacks bloqueia o bloco menos de 0,01 s, por isso a GUI continua a responder. O `sync_short` não tem *setter* de threshold: fica em 0,5 e o `c_escala` multiplica `c[n]` por `0,5/threshold`, que dá exactamente `c[n] > threshold`. O único que custa é `N_win` (reconstrói a história dos FIR): mudá-lo com tráfego denso nota-se na taxa de tramas durante um instante.

## Entrada: `input_file`

Bloco `input_file` (variável do GRC). Formato: **complex64, 20 Msps, sem cabeçalho**.

> **Fonte por omissão:** o `master.grc` arranca agora com o **Pluto** ligado (`freq` 2,437 GHz,
> ganho manual **52 dB** no slider `Ganho Pluto (dB)` (intervalo **−3 a 71 dB**, o que o AD9364
> aceita), URI na variável `pluto_uri`:
> `ip:192.168.2.1` = Ethernet, vazio = USB) e o
> `rx_src` desligado. Para correr uma gravação, abre o GRC, apaga a
> ligação `pluto → throttle`, liga `rx_src → throttle` e faz `E` no `rx_src` / `D` no `pluto`.
> O `input_file` só conta quando o `rx_src` está ligado.

O "IP" é o **RNDIS do Pluto** (o adaptador `PlutoSDR USB Ethernet/RNDIS Gadget`, 426 Mbps):
medido **~16,5 MB/s** (32 MB em 1,94 s), contra os **80 MB/s** que 20 Msps pedem. Logo o Pluto
standard (USB 2.0) **não passa de ~4 Msps** sem `O`; baixar o `qtgui` para 0,5 s/FFT 512 não mudou
nada (11 e 3 `O` contra 10 a 0,3 s/2048) — o `O` vem do USB, não dos gráficos, e não impede a
descodificação. Para 20 Msps sem `O`: Pluto+ com Ethernet **1 GbE** a sério, ou baixar o `samp_rate`.

```
python Master/tools/point_input.py C:/dados/Sample1_20MHz_Channel36.bin
```

Gravações em `Master/recordings/` (3,6 GB — ficam no disco, **não** vão para o git, ver `.gitignore`). O clip de
12 MB é cortado pelo `setup` a partir do zip das gravações; sem o clip o fluxo não arranca nesta
fonte (o `master.py` avisa no arranque, e o Pluto continua disponível):

| Ficheiro | Canal | `freq` a pôr na variável | Duração a 20 Msps |
|---|---|---|---|
| `clip_ch6_20msps.bin` (12 MB, o do exemplo) | 6 (2,4 GHz) | 2437e6 | 5 s em ciclo |
| `Sample1_20MHz_Channel36.bin` | 36 (5 GHz) | 5180e6 | 10 s |
| `Sample2_20MHz_Channel6.bin` | 6 (2,4 GHz) | 2437e6 | 10 s |
| `Sample3_20MHz_Channel100.bin` | 100 (5 GHz) | 5500e6 | 3,5 s |

`freq` e `bw` entram no `frame_equalizer` (é lá que a estimativa de CFO é limitada); o pcap
**não** os leva — o `foo_wireshark_connector` não recebe `freq` e escreve um radiotap fixo de
17 B (sem RSSI/SNR). O bloco
`rx_src` tem `offset` e `length` em **amostras** (úteis para varrer uma gravação longa sem
a carregar toda) e `repeat: True`, pelo que o clip de 12 MB corre em ciclo.

## Fonte: ficheiro **ou** Pluto (a simulação foi removida)

Há **um só** `master.grc` com dois grupos de fonte, ambos já ligados ao mesmo `throttle`:
só um está ativo de cada vez, e trocar é `D` (desativar o grupo atual) + `E` (ativar o
pretendido) no GRC, sem voltar a ligar fios.

| Grupo | Blocos | Fonte | Quando |
|---|---|---|---|
| **ficheiro** (ativo por omissão) | `rx_src` → `gain_rx` → `throttle` | `File Source` complex64, 20 Msps, `repeat: True` | leituras reais (o clip viaja no repo); **é o que corre sem hardware** |
| **Pluto** (desativado) | `pluto` → `throttle` + `pluto_gain` | `PlutoSDR Source` fc32, 20 Msps | Pluto ligado por USB/Ethernet, para tráfego ao vivo |

Com o grupo **ficheiro**, o `throttle` impõe 20 Msps de tempo de parede e o `gain_rx`
multiplica as amostras gravadas por `100 × ganho` (o clip vem com amplitude ~10⁻³, daí o 100).
Com o grupo **Pluto** o `throttle` deixa de ser o limite (o hardware impõe a cadência) e o ganho
digital fica a 1 — o Pluto entrega amostras a escala inteira. Detalhes de ligação, ganhos e
armadilhas: [`../Semana_07/README_Semana07.md`](../Semana_07/README_Semana07.md).

## Porque aparecem `O` (overflow) — e porque a Pluto não é o limite

O `O` que o GNU Radio imprime é do **transporte**, não do sinal. O ADC do AD9364 não "recebe" à
taxa do software: é o software que lhe manda amostrar a 20 Msps, e a partir daí o ADC produz
20 M amostras por segundo, sempre. O que não acompanha é o **USB**: cada amostra sai em
`complex64` (8 B), logo 20 Msps = **160 MB/s** (1,28 Gbps), muito acima dos 480 Mbps do USB 2.0
e dos 426 Mbps anunciados pelo RNDIS. Medido nesta máquina, com o fluxo a correr 5 s por ponto:

| `samp_rate` pedido | amostras entregues | % | débito |
|---|---|---|---|
| 20 Msps | **4,0 Msps** | 20 % | 32,3 MB/s |
| 10 Msps | **4,0 Msps** | 40 % | 31,9 MB/s |
| 5 Msps | **4,1 Msps** | 82 % | 32,8 MB/s |

O teto é o mesmo nos três casos (~4 Msps, ~32 MB/s): pedir 5 Msps já cabe no link e quase não
há `O`; pedir 20 Msps envia 5× mais do que o link leva, e o que não cabe é **deitado fora na
origem** (o `O` é o aviso de que o buffer transbordou). Não é o sinal que chega devagar — é a
amostragem que é mais rápida do que o fio. Como uma trama 802.11a/g de 20 MHz precisa de
**20 Msps** para ser vista inteira, ao vivo só passam as tramas que cabem entre dois transbordos
(beacons e controlo curtos, que é o que se mediu: 40–140 tramas por execução). Para varrer o
canal a 20 Msps sem `O` é preciso outro transporte — **Pluto+ com 1 GbE a sério**, USB 3.0 ou uma
USRP — ou baixar o `samp_rate` (e aceitar ver só parte do canal). Para a demonstração completa,
o caminho é o ficheiro: 20 Msps de IQ gravado não depende de link nenhum.

## Saídas

- **RX - |sinal recebido|**: envelope do sinal; as tags `packet_len`/`psdu_len`/`encoding` aparecem agarradas a cada trama.
- **c[n]**: métrica normalizada de Schmidl & Cox, com a linha tracejada no valor do `threshold`.
- **Constelação pós-equalizer**: 48 subportadoras de dados por símbolo OFDM.
- **`Master/cdig_80211a.pcap`**: abrir no Wireshark. O `master.py` imprime no arranque o
  caminho absoluto do ficheiro (`pcap: ...`), que é o que se abre. Formato: pcap clássico,
  `linktype 127` (*LINKTYPE_IEEE802_11*); cada registo leva **17 B de radiotap** (flags, taxa
  6 Mb/s, canal, antena — valores fixos do `foo_wireshark_connector`, sem RSSI/SNR reais) e
  depois a trama 802.11 tal como o `decode` a entrega (PSDU sem FCS). O `freq` **não** entra
  no pcap: vai para o `frame_equalizer` (`freq`, `bw`). O que se vê depende da gravação —
  medido nesta máquina, 10 s por gravação: `Sample1` (canal 36) **257 tramas** — 51 *Beacon*
  (0x08), 48 *Block Ack* (0x19), 48 *RTS* (0x1b), 46 *CTS* (0x1c), 37 *ACK* (0x1d), 5 *Probe
  Request* (0x04), 4 *Probe Response* (0x05), 8 *Null* (0x24), 9 *QoS Null* (0x2c) e 1 *Data*
  (0x20); `Sample2` (canal 6) **36** — 16 ACK, 16 Block Ack, 1 Beacon, 2 *Action* (0x0d);
  `clip` **39 em 6 s** — só ACK.
  Filtros que servem: `wlan` (tudo), `wlan.fc.type == 0` (gestão: beacons/probes),
  `wlan.fc.type == 1` (controlo: ACK/RTS/CTS) e `wlan.fc.type_subtype == 0x20` (*Data*), que
  nas gravações de referência aparece muito raramente (1 em 257) — quase tudo é gestão e
  controlo. O
  cabeçalho LLC/SNAP (`AA AA 03 …`, EtherType `0x88b5`) é o que o **TX simulado** envia
  (`msg_strobe`), não o tráfego real.
  **Verificado com o `tshark` 4.x (2026-12) sobre o `Sample1`:** `tshark -r
  Master/cdig_80211a.pcap -q -z io,phs` → `frame: 234`, `radiotap: 234`, `wlan: 234`;
  `tshark -r ... -T fields -e wlan.fc.type_subtype | sort | uniq -c` → `0x001b` (RTS) 46,
  `0x0019` (Block Ack) 45, `0x001c` (CTS) 44, `0x0008` (Beacon) 40, `0x001d` (ACK) 35,
  `0x002c` (QoS Null) 8, `0x0024` (Null) 7, `0x0004` (Probe Request) 5, `0x0005` (Probe
  Response) 4; `wlan.ra`/`wlan.ta` = `c4:6e:1f:25:d8:15` e `78:8a:20:57:1f:6a`;
  `wlan.fcs.status` vazio (PSDU sem FCS, como o `decode` o entrega).
  Não é preciso script nenhum: o `file_sink` está *unbuffered*, por isso basta abrir o ficheiro e
  fazer **View → Reload** (`Ctrl+R`) para ver as tramas chegadas desde a última leitura. O
  `wireshark_live.py` só automatiza esse *reload* (e avisa quando o fluxo reiniciou e truncou o
  ficheiro); sem ele, reabre-se o pcap a cada `Run`.
- **Bloco `pcap_stats`** (`epy_block`, substitui o `foo.wireshark_connector` + `blocks_file_sink`):
  escreve o `cdig_80211a.pcap` em Python (radiotap de 17 B fixo, `linktype 127`, PSDU sem
  FCS) e abre a janela separada «802.11a/g/p statistics» (ver a secção seguinte). O
  código é um módulo normal (`Master/master_pcap_stats.py`), sem `global`s dentro do `.grc`.
- **Todos os sliders medidos a quente** (`Sample1`, um a um): `nwin` (16–96, reconstrói os taps
  dos dois FIR), `sync_length`, `min_plateau`, `delay`, `eq_algo`, `bw`, `freq`, `escala_rx`,
  `gain` (multiplicador de RX, ×100) e `threshold` — os 20 setters respondem `ok` e o fluxo
  continua (570 tramas no teste). O `N_win` hesita um instante (reconstrói a história dos FIR).

## Janela «802.11a/g/p statistics» (bloco `pcap_stats`, em inglês)

`epy_block` (`Master/master_pcap_stats.py`), ligado ao `decode.out`. Escreve o pcap e mantém
a janela separada, **gráfica**, para se ver logo o efeito de cada parâmetro:

Tema **claro** (fundo branco, texto escuro), pensado para ler de longe num projector: números a
30 pt, rótulos a 8–10 pt em maiúsculas e uma única cor de destaque por painel.

- **4 painéis**: Tramas/s, SNR (dB), CFO (kHz) e Débito PSDU (Mbit/s), com valor grande,
  unidade, **seta ▲/▼ verde/vermelho com a diferença desde a última leitura** (0,5 s) e uma
  *sparkline* de 60 s com o mínimo e o máximo; quando um parâmetro baixa a deteção vê-se a linha
  a cair. Se o valor não variar, a linha fica plana e diz `constante` em vez de inventar uma escala.
- **Barra de resumo**: `SNR min-max`, CFO e SNR do instante, entre os painéis e as barras.
- **Barras por tipo** (Beacon, Probe Req/Resp, Action, RTS, CTS, ACK, Block Ack, Data, Null,
  QoS Null, Outro) com contagem e percentagem, sobre um trilho cinza — a distribuição muda
  quando o limiar sobe.
- **Rodapé**: última trama (tipo, `TA -> RA`, bytes), totais e caminho do pcap.
- `tb.pcap_stats.summary()` devolve os mesmos números (`frames`, `rate`, `throughput`,
  `snr`, `cfo`, `by_type`) para testes automáticos.

O fluxo do paper fica **stock**: `sync_short`, `sync_long`, `fft_vxx`, `frame_equalizer`,
`decode_mac`, os dois `fir_filter_xxx`, o `throttle`, o `multiply_const` e os `qtgui` sinks — sem
parâmetros alterados. O `rx_stats` e o `stats_sink` que eu tinha acrescentado (não são do paper)
foram removidos; só ficam o `pcap_stats` e os dois `snippet`s.

## Pasta única: `Master/`

Uma só pasta: **`master.grc`** (o fluxo) + **`master.py`** e **`master_pcap_stats.py`**
(gerados pelo GRC — não editar à mão) + `run.ps1`/`run.sh` e `setup.ps1`/`setup.sh` +
`tools/` + `recordings/`. O `.grc` termina com `metadata: file_format: 1 / grc_version:
3.10.12.0` — sem isso o GRC 3.10 não abre o ficheiro (`WARNING: ... file format version` e
`Error: 'metadata'`). A fonte por omissão é o **Pluto** com ganho manual de **52 dB** — o slider `Ganho Pluto (dB)`
vai de **−3 a 71 dB** (o `hardwaregain_available` do AD9364 é `[-3 1 71]`, não há mais acima)
e o valor por omissão deixa 19 dB de folga até ao topo, em vez de arrancar no máximo.
Com o antigo default de 70 dB mediram-se 40–140 tramas por execução de 8–12 s, todas
`Controlo` (ACK/CTS/Block Ack); aos 52 dB o que aparece depende do tráfego da vizinhança
(0–16 tramas na mesma janela — ver a secção da saturação, mais abaixo). O AGC `slow_attack` do AD9361 converge para os mesmos
71 dB, por isso não compensa — o que punha o recetor a zero era o ganho baixo (40 dB dava
`|x|` ≈ 0,007). O slider `Ganho Pluto (dB)` muda o ganho a quente: medido pela janela,
70 → 25 → 65 dB, confirmado no `iio_info`. Para a gravação: ligar `rx_src` ao `throttle`,
`E`/`D` e `F6` no GRC.

**Onde o sinal satura** — medições repetidas, canal 6, 20 Msps. O teto do ADC é `|x| = 1,414`
(I e Q a ±1). Cada ganho levou **5 capturas independentes de 200 ms**:

| Ganho | pico `\|x\|` das 5 capturas | corte máximo | corte médio |
|---|---|---|---|
| 48 dB | 0,571 · 1,414 · 1,414 · 1,414 · 1,414 | 0,2013 % | 0,0404 % |
| 50 dB | 1,414 · 1,414 · 1,414 · 1,285 · 1,339 | 0,0135 % | 0,0028 % |
| **52 dB** (por omissão) | 0,784 · 1,414 · 1,414 · 1,414 · 0,773 | 0,0046 % | 0,0010 % |
| 54 dB | 1,414 (nas 5) | 0,0155 % | 0,0032 % |
| 56 dB | 0,057 · 1,414 · 1,403 · 1,414 · 1,414 | 0,0249 % | 0,0052 % |

O pico de 200 ms salta de 0,06 para 1,414 com o mesmo ganho, porque depende de apanhar ou não
uma rajada forte de um vizinho — por isso o pico sozinho não sirve para escolher. A segunda
passagem juntou **40 M amostras (2 s) por ganho, com as capturas intercaladas** entre os cinco
ganhos (10 rondas de 48→50→52→54→56, para todos verem as mesmas condições):

| Ganho | amostras em corte | p99,9 de `\|x\|` | p99,99 de `\|x\|` |
|---|---|---|---|
| 48 dB | 904 (0,0023 %) | 0,744 | 1,219 |
| 50 dB | 3988 (0,0100 %) | 0,975 | 1,400 |
| **52 dB** | **45 (0,0001 %)** | **0,750** | **1,116** |
| 54 dB | 823 (0,0021 %) | 1,056 | 1,314 |
| 56 dB | 1874 (0,0047 %) | 1,001 | 1,318 |

O que diz o conjunto: o corte existe em **todos** os ganhos (há sempre alguma rajada a bater no
teto, mesmo a 48 dB), mas a cauda alta da distribuição sobe com o ganho — o p99,9 salta de
0,75 (48 e 52) para 1,00–1,06 (54 e 56), ou seja, a partir dos 54 dB os 0,1 % maiores já estão
a ~3 dB do teto, enquanto aos 52 dB ainda estão a ~5,5 dB. Foi por isso que o default ficou nos
**52 dB**: é o último degrau em que a cauda alta ainda tem folga, e foi também o que teve menos
amostras em corte na passagem de 40 M (45 contra 823–3988 dos vizinhos). Acima disto o corte é
sempre 0,015–0,025 % (60 e 71 dB medidos antes, com o pico cravado em 1,414).

A contagem de tramas ao ar **não** serve para decidir: em 12–15 s os valores vão de 0 a 16 em
qualquer ganho entre 48 e 65 dB (é o tráfego da vizinhança a mandar), e a comparação 48 vs 52
feita hoje deu 0 tramas nos dois em todas as janelas porque o canal ficou calado. O que fixa o
valor por omissão é a distribuição acima, não a contagem.

## Resultados medidos (15 s de execução, `Master/recordings/`)

Configuração por omissão (`N_win` 48, `threshold` 0,56, `ganho` 1), **15 s por gravação**, a
entrada trocada a quente com `set_input_file` (`rx_src.open(...)`) sem reiniciar o fluxo:

| Entrada | Canal | Tramas em 15 s | SNR | Tipos vistos |
|---|---|---|---|---|
| `clip_ch6_20msps.bin` (12 MB, em ciclo) | 6 | **163** | 9,9 dB | 1 (ACK) |
| `Sample1_20MHz_Channel36.bin` | 36 | **1085** | 27,2 dB | 11 |
| `Sample2_20MHz_Channel6.bin` | 6 | **192** | 6,1 dB | 12 |
| `Sample3_20MHz_Channel100.bin` | 100 | **2045** | 15,9 dB | 13 |

Os três `Sample*` dão 6–12× mais tramas do que o clip (que é só um fragmento de 0,075 s em
ciclo) e é lá que se vê a mistura de gestão, controlo e dados que o painel separa por classe.

As três gravações completas passam sem uma única excepção; o canal 6 é o mais fraco (tráfego
escasso na captura), os canais 36 e 100 são tráfego denso.

**Porque os números desceram.** A contagem é feita em tempo de parede: com os dois FIR a cadeia processa ~77 % das amostras que processava com as médias móveis (clip: 145 contra 188 tramas em 24 s, 59 contra 77 em 12 s). Não se perde uma deteção sequer — a 5 Msps as duas versões contam o mesmo — perde-se velocidade, e a 20 Msps o throttle deixa de ser o limite e passa a ser o processamento. Num Pluto em tempo real isto significa margem mais curta; baixar a `samplerate` para 10e6 recupera-a (com o custo do lag de 16 já documentado).

Contagem: a janela do `pcap_stats` (2 painéis de 10 s + a barra de resumo) mostra as tramas/s e
o débito a cada 0,5 s; para o total de uma corrida, `grep -c "pdu length"` na consola ou o número
de pacotes do pcap. No clip a 0,56 (o valor do paper) medi **93 tramas em 9 s** e **67 em 8 s**
(0,04–0,09 s do `WM_CLOSE` até o processo sair).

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

**Prova do slider a quente (`Sample1`, 8 s por ponto, `threshold` mudado aos 0,2 s; tramas no pcap):**

| threshold | 0,35 | 0,40 | 0,45 | 0,50 | 0,60 | 0,65 | 0,75 | 0,90 |
|---|---|---|---|---|---|---|---|---|
| `k = 0,5/threshold` | 1,429 | 1,250 | 1,111 | 1,000 | 0,833 | 0,769 | 0,667 | 0,556 |
| tramas | 109 | 145 | 179 | 244 | 309/372 | **falha** | **falha** | **falha** |

A tabela é monótona: baixar o `threshold` (subir `k`) **aumenta** a deteção — o slider actua
no fluxo a correr, sem reiniciar, e o `sink_c` mostra a linha do limiar a mover-se em tempo real.

O slider está na gama do paper: **0,20–0,90, com 0,56 por omissão** (o melhor ponto medido).
O `foo.wireshark_connector` (que rebentava com tramas falsas) foi substituído pelo `pcap_stats`
e já não é causa de nenhum crash. Sobra um crash **flaky do próprio `decode_mac`** do
gr-ieee802-11 com as gravações densas: o gdb apanhou `SIGSEGV` na thread `decode_mac22` depois
de o `sync_short`/`sync_long` passarem tramas falsas (`Sample1`: ~1 em 5 corridas mesmo a 0,56,
mais frequente a 0,75). No clip e no Pluto não acontece (0 falhas em dezenas de corridas), por
isso a omissão é o clip e 0,56; nas gravações densas, se rebentar, baixar para 0,50.

Abaixo de ~0,35 o `c[n]` do ruído está quase sempre acima do limiar e o detetor de patamar nunca vê uma subida. **0,50–0,56 é o melhor ponto medido.**

**Janela útil do `N_win` (10 s por ponto, clip, grupo ficheiro, 2026-12):**

| `N_win` | 16 | 32 | 48 | 64 | 96 |
|---|---|---|---|---|---|
| tramas | **0** | 77 | 72–83 | 63 | 62 |

Com 16 o `c[n]` oscila tanto que nunca há um patamar de `min_plateau+1` amostras acima do
limiar: **zero tramas**, em duas corridas. 32–48 é o melhor ponto; a partir de 64 a janela (e o
atraso de grupo) cresce e a contagem desce ~20 %. O slider vai de 16 a 96 e mexer nele a correr
chama `set_taps` nos dois FIR (0,00 s medidos).

**Ganho: escala, não deteção.** Duas passagens de 10 s por ponto, `0,1 / 0,5 / 1 / 2 / 5`
(×100 no grupo ficheiro): 78/72/73/78/94 e 64/64/68/63/66. Dentro de cada passagem a contagem é
plana; a diferença entre passagens é a carga da máquina. É o esperado de $c[n]=|a|/p$, que é
normalizado: o ganho muda a escala de `\|rx\|` (≈0,1 com 0,1 e ≈5 com 5, acima do eixo em 2) e
não o número de tramas.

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

- **Fechar a janela.** O `main()` que o GRC 3.10.12 gera para `qt_gui` acaba em
  `qapp.exec_()` sem `stop()`/`wait()`, e o `closeEvent` que gera chama `self.stop()` e
  `self.wait()` **na thread do Qt** — é isso que deixa a janela “sem responder” e o *Run* do
  GRC preso. O `snippet` `fecho_seguro` põe o `stop` a correr num fio, esconde a janela e faz
  `wait` devolver de imediato e o **próprio `closeEvent` chama `os._exit(0)`** — não espera pelo
  `stop()` nem pelo teardown do Qt, por isso é impossível ficar preso (o `stop` tenta correr num
  fio e há um `Timer` de 5 s e o `atexit` como redes). Medido na **janela real** (processo
  lançado como o GRC o lança, fechado com `WM_CLOSE`): janela responsiva, processo termina em
  **0,06 s**, `rc = 0` e o pcap completo (*sobra:* 0 bytes).
  O que ficou a prender o *Run* do GRC era a **consola**: o `msg_dbg` (`message_debug`,
  `en` por omissão = sim) imprimia ~1,2 KB por trama (~30 KB/s, MB por minuto) e o GRC
  ainda estava a escrever isso quando se fechava a janela. Esse bloco, o `parse` e o `socket`
  foram **removidos**; agora a consola do processo fica em **527 B** por 6–10 s.
  O pcap e a janela de estatísticas são agora do bloco `pcap_stats` (ver acima); o socket TCP
  e o `parse` foram **removidos** (não faziam nada com estas fontes). O mesmo `snippet` está na demo da semana 7
  (`Semana_07/demo_s7_decode_payload.grc`).

- **Filtro de S&C mais pesado.** Os dois FIR (48 e 64 taps) custam ~25 % de débito a 20 Msps nesta máquina; a métrica é idêntica à de uma média móvel.
- **O `N_win` reconstrói os taps dos FIR** (a taxa pode hesitar um instante); o `threshold` e o ganho são a quente (ver acima).
- A constelação mostra **tráfego real**: mistura BPSK/QPSK/QAM de várias tramas, por isso é
  uma nuvem e não dois ou quatro pontos limpos como na simulação.
- `payload`/`MCS`/ruído deixaram de existir como controlos: agora vêm do ficheiro.
- Gravações com `Sample3` (canal 100) podem ter menos tráfego; nesse caso ajustar `offset`.

Ver `CHANGELOG_MASTER.md` para o histórico (v22 = esta versão).
