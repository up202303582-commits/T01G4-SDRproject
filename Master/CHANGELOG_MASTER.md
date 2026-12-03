# CHANGELOG — flowgraph *master* (v1 → v10)

> **CDIG 2025/26 · Projeto SDR · recetor OFDM IEEE 802.11a/g/p em GNU Radio**
> Versão de referência: GNU Radio **3.10.12** + `gr-ieee802-11` (build 2025-09) + `gr-foo`
> **v10 em diante:** o master deixa de simular e passa a ler **IQ gravado** (file source, complex64 a 20 Msps). Compila com `grcc` (0 erros) e corre sem hardware; a instalação e o arranque estão automatizados em `setup.ps1`/`setup.sh` e `run.ps1`/`run.sh` (ver `README_MASTER.md`).

> **Versão única.** Esta pasta entrega apenas o fluxo final — `Master/master.grc`. As versões intermédias (v1–v5) foram removidas do repositório; fica aqui o registo do que cada uma acrescentou.

## Como usar

```bash
Master\setup.ps1                       # instala tudo numa maquina nova (Linux: bash Master/setup.sh)
Master\run.ps1                         # gera o .py e corre (Linux: bash Master/run.sh)
gnuradio-companion Master/master.grc   # ou abrir no GRC e carregar em Run
```

O fluxo é **autónomo**: a entrada por omissão é `recordings/clip_ch6_20msps.bin` (12 MB, dentro do repositório, corrido em ciclo). As gravações completas (1,6 GB cada) ficam fora do git; `tools/point_input.py` aponta o `input_file` a qualquer uma delas. É preciso **GNU Radio 3.10 + gr-ieee802-11 + gr-foo** (o `setup` trata disso).

---

## Quadro-resumo

| Versão | Acrescenta | Parâmetros novos | Estado |
|---|---|---|---|
| **v1** | cadeia Schmidl & Cox + probes de $c[n]$ e $p[n]$ | `N_win`, `noise`, `gain`, `payload_len`, `interval`, `pad_tail` | ✅ compila · ✅ deteta e descodifica |
| **v2** | `sync_short` + tags + diagnóstico de deteção | `threshold`, `min_plateau`, `encoding` | ✅ compila · ✅ varrimento de threshold medido |
| **v3** | `sync_long` + ramo atrasado + picos do *matched filter* | `sync_length`, `delay`, `cfo_hz` (só master) | ✅ compila · ✅ SL/delay medidos |
| **v4** | FFT + equalizer + constelações pré/pós + espectro | `algo` (LS/LMS/COMB/STA) | ✅ compila · ✅ MCS×ruído medido |
| **v5** | `decode_mac` + metadados + tags por símbolo + pcap | — | ✅ compila · ✅ PDUs válidos |
| **v6** | `parse_mac` → pcap + Socket PDU TCP | porta 52001 | ✅ compila · ✅ pcap/socket |
| **v7** | simplificação: só constelação pós-equalizer + 6 parâmetros | — | ✅ compila · ✅ 60–80 PDUs/8 s |
| **v8** | sinal recebido, `c[n]`, constelação com marcadores + throttle | `payload_len` (10–1500 B) | ✅ compila · ✅ GUI responsiva |
| **v9** | ruído 0–1,0 (atravessa o penhasco) + matriz de experiências medida | — | ✅ compila · ✅ 0 tramas acima de 0,8 de ruído |
| **v10** | **gravações reais**: file source, cadeia TX removida, ganho real, pcap corrigido, setup/run automáticos | `Janela S&C`, `Threshold`, `Ganho RX` | ✅ compila · ✅ 93 tramas/15 s do clip |

---

## v1 — base funcional + instrumentação da Semana 1

**Objetivo.** Ter um fluxo que gera tramas 802.11a e mostra a métrica de deteção, sem hardware.

**Delta face a v0 (projeto inicial).** O projeto original dependia do Pluto e de ficheiros `.cfile`; aqui o transmissor é sintetizado em GRC (`ieee802_11_mac` → `ieee802_11_mapper` → alocador → IFFT → CP) e o canal é AWGN. A cadeia de deteção usa as mesmas equações (1)–(3), com a **normalização da implementação** ($p$ sobre $N_{win}+16$).

**O que observar.** $c[n]$ com patamar em $\approx0{,}75$ e ruído em $\approx0{,}11$; $p[n]$ com rampa de 64 amostras.

**Verificação.** $c_{max}$ medido: 0,497 / 0,668 / 0,755 para $N_{win}=16/32/48$ — coincide com o teto $N/(N+16)$.

**Correção de runtime.** O `foo_packet_pad2` é *tagged stream* e exige um buffer de saída com espaço para a trama inteira mais `pad_front`/`pad_tail`; com o buffer por omissão o thread aborta com `Buffer too small for min_noutput_items` e o fluxo pára em silêncio. Todos os flowgraphs trazem `minoutbuf = 65536` no bloco `pad`.

**Limitação conhecida.** A divisão por $p$ não tem guarda: no silêncio absoluto, $c[n]$ pode ser `inf`/`nan`.

---

## v2 — controlo dinâmico de `threshold`, ganho e diagnóstico do Sync Short

**Objetivo.** Transformar a métrica numa decisão e poder variar os parâmetros em tempo real.

**Delta.** Entra o `ieee802_11_sync_short` com `threshold` e `min_plateau` em *sliders*; o ganho passa a ser aplicado **antes** do ruído (emula o LNA); o `Tag Debug` mostra `wifi_start` e o respetivo valor (CFO grosseira em rad/amostra).

**Medições (4 s ≈ 40 tramas, BPSK 1/2).**

| `threshold` | 0,40 | 0,56 | 0,70 | 0,75 | 0,78 | 0,80 |
|---|---|---|---|---|---|---|
| tramas | 37 | 36 | 36 | 36 | 0 | 0 |

**Conclusão documentada.** O teto $48/64=0{,}75$ explica a falha total acima de 0,75 — não é "má sorte" nem ruído.

**Limitação conhecida.** `N_win` não é aplicável a quente (os taps são calculados na construção): mudar o slider obriga a reiniciar o flowgraph.

---

## v3 — Sync Long, atraso variável e visualização dos picos

**Objetivo.** Alinhar símbolos e corrigir a CFO fina, com instrumentação da Figura 3.

**Delta.** Entram `sync_long`, o ramo atrasado (`delay`) e uma sonda com os **64 coeficientes do LTS** (`ltf_mf` → `sink_ltf`), que reproduz os dois picos separados de 64 amostras. O master acrescenta `cfo_hz`, injetado no canal.

**Medições (4 s).**

| `sync_length` (com `delay` = SL) | 200 | 216 | 224 | 240 | 320 | 480 |
|---|---|---|---|---|---|---|
| tramas | 0 | 0 | 36 | 36 | 36 | 36 |

| `delay` (SL = 320) | 240 | 300 | 320 | 340 | 400 |
|---|---|---|---|---|---|
| tramas | 0 | 0 | 35 | 20 | 0 |

**Conclusão documentada.** $D = \text{SYNC\_LENGTH}$ é uma invariante do bloco; o mínimo de SL a 20 Msps é 224 amostras (2,8 símbolos). O par (320, 240) — comum em flowgraphs de laboratório — **não funciona**.

**Limitação conhecida.** Com `cfo_hz` muito grande (> 300 kHz) a estimativa grosseira entra na zona de ambiguidade ($\pm f_s/32$).

---

## v4 — FFT, equalizer e constelações

**Objetivo.** Ver o sinal no domínio da frequência e comparar algoritmos/constelações.

**Delta.** `stream_to_vector(64)` → `fft_vxx` → `frame_equalizer`; `const_pre` (64 bins antes do equalizer), `const_post` (48 pontos entregues pela mensagem `symbols`), `spec` (espectro) e seletor `algo` (LS/LMS/COMB/STA).

**Medições (3 s ≈ 30 tramas).**

| MCS | ruído 0,10 | 0,30 | 0,50 |
|---|---|---|---|
| BPSK 1/2 | 27 | 27 | 27 |
| QPSK 1/2 | 27 | 27 | 19 |
| 16-QAM 1/2 | 27 | 7 | 0 |
| 64-QAM 2/3 | 26 | 0 | 0 |

**Conclusão documentada.** A limitação do artigo (equalização de magnitude) já não impede QAM em canal plano, mas traduz-se numa **sensibilidade 4–6 dB maior por escalão**. É a leitura correta a colocar no relatório.

**Limitação conhecida.** `const_post` só recebe símbolos de dados (o SIGNAL não é publicado na mensagem `symbols`).

---

## v5 — debug de tags, SIGNAL e *soft-bits*

**Objetivo.** Fechar a cadeia até ao PDU e tornar visível a informação do SIGNAL.

**Delta.** Entram `decode_mac` (com `log=True`), `msg_dbg` (metadados do PDU) e `tag_dbg_eq` (tags por símbolo: `frame bytes`, `encoding`, `snr`, `frequency offset`, `csi`). O pcap passa a ser escrito.

**O que observar.** `frame bytes = payload_len + 28` (24 B de cabeçalho + 4 de FCS); `encoding` acompanha o MCS escolhido; com CFO injetado, `frequency offset` fica na ordem de grandeza correta.

**Limitação conhecida.** O `decode_mac` é monolítico: não há forma de injetar um Viterbi alternativo sem alterar o código C++ (candidato a "novo bloco" numa fase seguinte).

---

## v6 — recetor completo com Socket PDU/Wireshark

**Objetivo.** Versão final (até à Semana 6): tudo o que as semanas anteriores pedem, num único fluxo.

**Delta.** `parse_mac` → `foo_wireshark_connector` (pcap, DLT 127) + `network_socket_pdu` (TCP 52001). Painel de parâmetros completo.

**Verificação.** 36–37 tramas por 4 s a BPSK 1/2 com ruído 0,01; PDUs de 34 B (payload 10 B, FCS removido) com `src 23:23:…` e `dst 42:42:…`; pcap legível no Wireshark (Data, subtipo 0x20).

**Limitações conhecidas.**
- sem cabeçalho radiotap → o pcap não transporta RSSI/SNR;
- um ficheiro pcap por execução (`append=False`);
- o socket é servidor TCP: quem ligar tem de o fazer depois de o fluxo arrancar.

**Como ver no Wireshark.** O `pcap` é escrito em `cdig_80211a.pcap` no **diretório de trabalho** da execução; abrir esse ficheiro em Wireshark (`wlan.fc.type_subtype == 0x20`). O socket TCP `127.0.0.1:52001` **não** é lido pelo Wireshark — o Wireshark não liga a sockets: para o socket é preciso um cliente (`nc 127.0.0.1 52001`). Verificado com `tshark -r`: 113 tramas de 51 B, `radiotap → wlan → llc → data`, FC `0x0008`.



---

## v7 — versão final simplificada

**Objetivo.** Um fluxo só com o que decide o resultado: descodificar tramas e ver a constelação, mexendo em poucos parâmetros. O v6 era bom para explicar cada bloco, mas tinha seis gráficos e quatro *debug* de tags que não mudam o resultado.

**Removido face a v6 (17 blocos, 10 ligações):** `ltf_mf` + `ltf_mag` + `sink_ltf` (Figura 3), os gráficos `c[n]` (`sink_c`) e `p[n]` (`sink_p`), `const_pre` + `v2s_pre`, o espectro `spec` e os `tag_dbg_short` / `tag_dbg_long` / `tag_dbg_eq`. A cadeia de Schmidl & Cox (`mult`, `conj`, `d16`, `ma_c`, `mag_c`, `mag2`, `ma_p`, `div`) **fica**: é entrada obrigatória do `sync_short` (3 portas), só deixou de ter gráfico.

**O que ficou no painel (6 controlos):** `MCS`, `Equalizador`, `Ruido`, `Ganho RX`, `CFO` e `Threshold`. Ficam fixos como variáveis da canvas (valores já medidos): `N_win=48`, `min_plateau=2`, `sync_length=delay=320`, `payload_len=10 B`, `interval=100 ms`, `pad_tail=4000`.

**Resultado visível:** constelação de 48 pontos pós-equalizer (a nuvem pré-FFT saiu — mostrava 64 bins, incluindo nulos e pilotos), PDUs na consola (`pdu length`) e o `cdig_80211a.pcap`.

**Matriz de experiências.**

| Variar | O que olhar | Leitura |
|---|---|---|
| MCS | constelação (2/4/16/64 pontos) e nº de PDUs | um escalão de QAM custa ~4–6 dB |
| Ruído | dispersão dos pontos | a partir de ~0,5 (BPSK 1/2) deixam de sair tramas |
| Ganho RX | constelação e contagem | o detetor é invariante ao ganho (c[n] normalizado) |
| CFO | pontos a rodar / em círculo | CFO residual degrada a fase até o equalizador perder o *lock* |
| Threshold | nº de tramas detetadas | acima de 0,75 (= N_win/(N_win+16)) nunca deteta |
| Equalizador | constelação e contagem | LS vs LMS / COMB / STA |

## v8 — o que o receptor recebe, e porquê

**O que faltava face ao guião.** O guião (semana 2) mede *tramas enviadas / triggers / tramas descodificadas* a variar SNR, `threshold`, `min_plateau` e payload; as checklists das semanas 1–4 pedem ainda `c[n]`/`p[n]`, o sinal recebido e as constelações pré/pós-equalizador. O v7 só tinha a constelação — sem ver a métrica de deteção nem o sinal, nenhum varrimento se explica.

**Acrescentado.**
- `sink_rx` — **RX - |sinal recebido| (tempo)**: envelope do que sai do canal, janela de 8192 amostras (410 µs = uma trama inteira). Lê-se o silêncio (~0,15 de ruído), a trama (~1,0) e, agarradas à trama, as tags `packet_len`, `psdu_len` e `encoding`. O `Ruido` e o `Ganho RX` mudam a amplitude à vista.
- `sink_c` — **c[n] - correlação normalizada** (Figura 2): patamar em 0,75 durante o STS, ruído em ~0,1, linha tracejada no limiar. É a leitura que justifica `threshold ≤ 0,75`.
- Constelação **com marcadores (círculos) e auto-escala** em vez de linha contínua: BPSK = dois aglomerados em I = ±1 (com espessura = ruído); QPSK = quatro, a ±0.7; 16-QAM = dezasseis. O `MCS` muda-a na hora.
- `payload_len` no painel (10–100 B) — o varrimento de payload do guião, limitado ao que esta cadeia descodifica: acima de ~140 B o `chunks_to_symbols` do gr-ieee802-11 aborta com `Buffer too small for min_noutput_items`. É o mesmo muro que o guião encontra mais tarde (22 tramas a 400 B, 0 a 600 B); aqui aparece mais cedo porque a cadeia tem `pad` + `throttle` a mais.
- **`throttle` a `samp_rate`** (20 Msps): sem hardware o fluxo corria o mais depressa possível e a janela ficava "não responde". É o aviso que o `grcc` já dava.

**Porque a BPSK é uma linha (e não está errada).** BPSK tem dois símbolos: +1 e −1 no eixo I, Q = 0. Uma "linha" de pontos é o resultado correto; com auto-escala vê-se a espessura (= ruído). Para ver pontos em 2D, escolher QPSK ou QAM no seletor `MCS` — à esquerda do painel.

**SNR em dB, sem instrumento.** O sinal do TX tem amplitude 1 e o ruído é gaussiano de desvio `noise`, logo SNR ≈ 20·log10(1/noise). A correspondência foi verificada contra o campo `snr` que o `decode_mac` põe nas mensagens: `noise = 0,05` → previsto 26,0 dB, medido 26,4–27,6 dB. Tabela rápida: 0,05 → 26 dB · 0,10 → 20 dB · 0,30 → 10 dB · 0,60 → 4 dB. É esta a abcissa das tabelas do guião.

**Consola.** `decode` e `parse` já não imprimem log próprio (`log: False`); fica só o `msg_dbg`, com um bloco `VERBOSE PDU DEBUG PRINT` por trama — é aí que se lê `snr` e `frequency offset`, e é aí que se conta (`grep -c 'pdu length'`).

**Efeito de cada controlo (o que olhar).**

| Controlo | Efeito imediato |
|---|---|
| `MCS` | constelação 2 → 4 → 16 → 64 aglomerados; PDUs por segundo. Índices: 0 = BPSK 1/2, 1 = BPSK 3/4, 2 = QPSK 1/2, 3 = QPSK 3/4, 4 = 16-QAM 1/2 … |
| `Ruido` | sinal RX mais grosso; c[n] com patamar mais curto/baixo; constelação mais espalhada; **acima de ~0,7 as tramas desaparecem** (medido: 0,6 → 56 tramas, 0,8 → 0). Faixa 0 a 1,0 para se poder atravessar o penhasco |
| `Ganho RX` | amplitude do sinal RX; a constelação e c[n] **não** mudam (detetor normalizado) |
| `CFO` | constelação roda e fecha em círculo quando o CFO residual passa o que o piloto corrige |
| `Threshold` | acima de 0,75 (teto = N_win/(N_win+16)) o c[n] nunca dispara e a constelação esvazia |
| `Equalizador` | LS/LMS/COMB/STA — muda a dispersão dos aglomerados |
| `Payload (B)` | tramas mais longas no RX (`psdu_len` nas tags e no pcap); 10–100 B descodificam, acima de ~140 B a cadeia aborta (ver acima) |

**Contagem de tramas.** Não há no GR 3.10 um bloco de contador com saída para o painel (nem `epy_block` nesta instalação); conta-se pelas linhas `pdu length` na consola (`python3 -u master.py`) ou pelo número de pacotes do `cdig_80211a.pcap`.

---

## v9 — matriz verificada (medida, não estimada)

Tudo abaixo foi medido nesta cadeia (canal AWGN + multitrayto do próprio fluxo, `noise` como variável), 8 s por ponto — logo ±2 tramas de ruído estatístico. Contagem por `grep -c 'pdu length'`.

**MCS (`encoding` 0–7), `noise` = 0,05, 8 s:**

| `encoding` | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| MCS | BPSK 1/2 | BPSK 3/4 | QPSK 1/2 | QPSK 3/4 | 16-QAM 1/2 | 16-QAM 3/4 | 64-QAM 2/3 | 64-QAM 3/4 |
| tramas | 37 | 58 | 58 | 57 | 58 | 58 | 58 | 56 |

Todos os oito descodificam — a constelação é que muda (2, 4, 16, 64 aglomerados). O 37 do MCS 0 é o arranque (a primeira trama sai ~1,5 s depois).

**Ruído → SNR medido → tramas (BPSK 1/2):**

| `noise` | 0,05 | 0,10 | 0,20 | 0,30 | 0,50 | 0,60 | 0,80 |
|---|---|---|---|---|---|---|---|
| `snr` da mensagem | 26,4 dB | 20,4 | 14,5 | 11,0 | 6,9 | 5,6 | — |
| tramas / 8 s | 57 | 63 | 59 | 53 | 56 | 56 | **0–3** |
| 20·log10(1/noise) | 26,0 | 20,0 | 14,0 | 10,5 | 6,0 | 4,4 | 1,9 |

O `snr` do recetor segue a baliza 20·log10(1/noise) dentro de ~1 dB. O penhasco está entre 0,6 e 0,8 (≈ 5 → 2 dB): a BPSK 1/2 aguenta até ~5 dB; a 0,8 saem 0 a 3 tramas (borda) e a constelação passa a ser uma nuvem aleatória. Zero tramas de forma estável acima de 0,8.

**Equalizador (`algo`) a QPSK 1/2:** LS 59 · LMS 59 · COMB 59 · STA 62 tramas. O algoritmo muda a **dispersão** dos aglomerados, não o número de tramas neste canal quase-estático.

**Ganho RX:** 1,0 → 26,4 dB/57 · 0,5 → 20,4 dB/57 · 0,1 → 6,9 dB/57 · 0,02 → **0**. Reduzir a amplitude também baixa a SNR: é o segundo caminho para o penhasco (o primeiro é o ruído).

## v10 — gravações reais em vez de simulação

**Porquê.** O trabalho tem de correr sobre as *readings* (`Wifi_Project_Baseband_recordings.zip`): 3 capturas de 20 MHz, IQ `complex64` (float32 I,Q intercalado), sem cabeçalho. Simular o transmissor deixou de fazer sentido — o recetor passou a ser o protagonista.

**O que mudou.**
- Entrada: `rx_src` (`blocks_file_source`, complex64, `repeat: True`) apontada pela variável `input_file`; `offset`/`length` em amostras para varrer gravações longas.
- `gain_rx` (`multiply_const`) aplica o **Ganho RX** — o sinal gravado vem com amplitude ~10⁻³, por isso o valor por omissão é 100.
- Removida a cadeia TX inteira (17 blocos: `msg_strobe`, `mac`, `mapper`, `hdr_gen`, `c2s_*`, `tsmux`, `alloc`, `ifft`, `cp`, `pad`, `gain_block`, `channel`) e os controlos que só faziam sentido em simulação (`noise`, `MCS`, `payload`, `CFO`, `algo`).
- Os três parâmetros obrigatórios passaram a ser **Janela S&C (N_win)**, **Threshold** e **Ganho RX**.

**Quem é tempo real e quem não é (medido, não suposto).** O GRC gera `set_<variável>` que só muda a variável; um bloco só se atualiza se o seu `.block.yml` declarar `callbacks`. Verifiquei os dois casos:
- `gain_rx` (`blocks_multiply_const_xx`) tem `set_k(...)` → o ganho muda **a correr**.
- `moving_average` (janela) e `sync_short` (threshold) não têm setter nenhum (`dir()` mostra apenas os métodos de `gr::block`) e o C++ do gr-ieee802-11 não expõe `set_threshold` → mudam com **Stop → Run**.

**pcap: estava vazio e ficou corrigido.** O `foo_wireshark_connector` estava alimentado pelo `parse_mac`, que entrega o *payload* Ethernet (sem cabeçalho 802.11) — escrevia só o cabeçalho de 24 B. Passou a ser alimentado pelo `decode_mac` (PSDU com DLT 127) e valida-se: 48 PDUs → **48 pacotes** no ficheiro, `wlan.fc.type_subtype == 0x001d` (ACKs), lidos com o `tshark`.

**Instalação numa máquina nova.** `setup.ps1` / `setup.sh`: encontra o conda (ou descarrega o radioconda), garante `gnuradio=3.10` + `gnuradio-ieee802_11` + `gnuradio-foo`, extrai as gravações se encontrar o zip, corta o clip de 12 MB e aponta o `input_file`. É idempotente (com tudo instalado não faz nada).

**Resultados medidos.** clip de 12 MB em ciclo → **93 tramas / 15 s**; `Sample2` (canal 6) → 90 / 20 s; `Sample1` (canal 36) → 107 / 25 s. SNR reportado pelo `decode_mac`: **8,8 – 12,7 dB**. Um clip de 12 MB só funciona a partir da amostra 3e6 (os primeiros 12 MB não têm tramas descodificáveis) — por isso o clip incluído começa aí.

## v11 — revisão face ao paper, guarda numérica e arranque sem fricção

**Verificação da métrica.** Recálculo amostra a amostra das eq. (1)–(3) de Schmidl & Cox sobre o clip, com os mesmos parâmetros do fluxo: teto teórico `N_win/(N_win+16) = 0,75`, medido **p99 = 0,72**, mediana **0,10**. A cadeia está de acordo com o paper (a tabela e as três diferenças conscientes estão no `README_MASTER.md`).

**Guarda na divisão.** Em silêncio `p → 0` e `|a|/p` estourava (`Inf`/`NaN`, a sair do eixo do gráfico). Entrou `p_eps` (+1e-9) antes do divisor: `c ≤ 1` fica garantido e o `c[n]` deixa de ter picos em silêncio.

**Janela útil do threshold, medida no clip (12 s por ponto):** 0,30 → 0 tramas · 0,40 → 51 · **0,56 → 70** · 0,80 → 0. Abaixo de ~0,35 o ruído fica acima do limiar e o detetor nunca vê uma subida; acima de ~0,72 nunca há patamar.

**Out of the box.** `run.ps1`/`run.sh` passaram a procurar o `grcc`/`python` (radioconda, miniconda ou PATH) em vez de assumirem um caminho, correm com `-u` e falham com uma mensagem que diz o que fazer. O `input_file` e o pcap continuam com caminho absoluto porque o avaliador do GRC não tem `__file__` — o `setup` é que reescreve o caminho em cada máquina.

## v12 — simplificação do canvas, entrada Pluto e semana 7

**Canvas mais simples.** As 30 notas soltas (uma por bloco, numa coluna à parte) foram substituídas por **6 notas consolidadas** junto ao fluxo: entrada, métrica (eq. 1–3), sincronismo, saída, controlos e constelação. Mesma informação agrupada por etapa; o `.grc` passa de 68 para 44 blocos e lê-se de cima para baixo.

**Entrada Pluto.** `tools/make_pluto.py` gera `master_pluto.grc` a partir do `master.grc`, trocando só a fonte: `iio_pluto_source` (fc32, 20 Msps, `frequency`/`samplerate` com *callbacks*), sem `throttle` (o hardware impõe a cadência) e com `Ganho RX` a 1 (o Pluto tem AGC próprio). O mesmo gerador produz a demo da semana 7. As duas versões não podem divergir porque saem do mesmo ficheiro.

**Semana 7.** `Semana_07/README_Semana07.md` (ligação, ganhos, USB, gravar do ar, armadilhas) + `Semana_07/demo_s7_pluto_deteccao.grc` (Pluto → `|rx|` + `c[n]`, 24 blocos).

Verificado: `grcc` rc = 0 nos três fluxos, 60–70 tramas em 12 s sobre o clip, pcap com o mesmo número de pacotes. A execução em Pluto não foi testada em hardware.

## v13 — pasta limpa, readings no sítio e layout do canvas

**Layout corrigido.** O master tinha **3 pares de blocos com a mesma coordenada** (`rx_src`/`mult`, `ma_c`/`sink_rx`, `samp_rate`/`input_file`) — herança das reescritas anteriores, ficavam empilhados no GRC. As coordenadas passaram a ser calculadas a partir do grafo de ligações: 18 colunas da esquerda para a direita (uma por nível), variáveis numa coluna à esquerda e as 6 notas à direita. Zero coordenadas repetidas.

**Readings na pasta.** `Master/recordings/` passou a ter as três gravações completas (3,6 GB) além do clip, e um `README.md` com canal/`freq`/duração. `.gitignore` novo exclui `Master/recordings/*.bin` (excepto o clip) — as gravações ficam no disco, o repositório não engorda.

**Pasta limpa.** Saíram os `.py` gerados das semanas 1 e 2 (regeneram-se com `grcc`), o zip de 743 MB das gravações (extraído e apagado depois de conferido) e a pasta antiga com o mesmo nome do repositório (experiências iniciais movidas para `arquivo/experiencias_iniciais/`).

**Medido nas três gravações completas (15 s):** Sample1 (canal 36) 837 tramas · Sample2 (canal 6) 65 · Sample3 (canal 100) 1109 · clip em ciclo 77–82. Nenhuma excepção.

**`make_pluto.py` reescrito** (o anterior perdia os números de porta e o cabeçalho `options:`): agora preserva as linhas de ligação originais e gera `master_pluto.grc` e a demo da semana 7 — ambos com `grcc` rc = 0. Numa segunda revisão saíram os restos que ficaram da reescrita: a função `conns_of()` (substituída por `conn_lines()`), as atribuições mortas `notas = []`/`pares2 = []` e a coordenada fixa do bloco Pluto (passa a herdar a posição do `rx_src` que substitui, para o layout do master mandar). A demo perdeu duas variáveis que ninguém usava (`bw`, `min_plateau`): 24 → 22 blocos.

**Wiki em inglês.** `Semana_07/week7/week7.md` — a página da semana 7 no **mesmo molde da `week1`** (que é a única página de wiki já publicada): título `# Week 7: ...`, secções numeradas 1 Objectives / 2 Background used / 3 Work done / 4 Results / 5 Effect of the threshold / 6 Limitations observed / 7 Files / 8 Next steps, bundle `week7/` com `files/` (as três cópias: `master_pluto.grc`, `demo_s7_pluto_deteccao.grc`, `make_pluto.py` — removidas na v14, ver abaixo) e marcador `[Add here ...]` onde faltam as capturas de hardware, como na week1. Os `|rx|` dentro de células de tabela foram escapados (`\|rx\|`) nos três READMEs, senão a tabela parte no GitHub; fora de tabelas ficam sem escape, senão aparecia a barra invertida.

## v14 — um só master: leituras e Pluto, sem cópias

**Pedido.** A semana 7 trazia uma segunda pasta, `Semana_07/week7/files/`, com um `master_pluto.grc`, um `make_pluto.py` e uma demo copiados à mão — três duplicados de ficheiros que já existem em `Master/`, e já divergentes entre si (a demo da cópia tinha 11 541 B contra 12 136 B da verdadeira). Havia ainda `Semana_07/master.py`, o Python que um `grcc` acidental gerou para dentro da pasta da semana.

**Feito.** `Semana_07/week7/files/` apagada; `Semana_07/master.py` apagado e ignorado no `.gitignore`. Fica **um** master, `Master/master.grc`, e **uma** versão Pluto gerada a partir dele, `Master/master_pluto.grc`, mais a demo `Semana_07/demo_s7_pluto_deteccao.grc`. O `make_pluto.py` escreve exactamente esses dois `.grc` e nada mais.

**Docs.** `week7.md` §7 passa a apontar para os caminhos do repositório (deixa de falar de `files/`); §3.4 nova descreve o demo e o que ele mostra. `README_Semana07.md` §3 ganha a lista do que observar no demo — e corrige a ideia de uma linha de `threshold` desenhada no gráfico: os `qtgui_time_sink_x` têm uma só porta, o limiar compara-se à mão com os patamares.

## v15 — semana 7 alinhada com o guião: descodificar o payload

**Correção de rumo.** O guião da disciplina (80211aRxGuide) define a **Week 7** como *work through decoding the payload* (secção 2.8): blocos dentro do `OFDM Decode MAC`, quantos símbolos são demodulados de cada vez, de-interleaving, de-scrambling e recuperação do seed. A versão anterior desta pasta tratava a semana como "pôr o recetor no ar com o Pluto", que no guião é matéria da Week 8. O Pluto passa a anexo.

**Demo nova.** `Semana_07/demo_s7_decode_payload.grc` (53 blocos, 39 ligações), no molde de simulação das semanas 5/6: `mac_tx` → `mapper` → `ifft` → `cp` → canal com ruído, e o recetor completo até ao `decode`, com `msg_dbg` e `pcap`. Quatro notas no canvas: demodulação, de-interleaving, descrambling e FCS. Corre headless e descodifica 78–83 tramas em 10 s.

**Números medidos** (`payload_len = 10`, PSDU 38 B, 10 s por ponto): `n_sym` = 14 (BPSK 1/2), 7 (QPSK 1/2), 5 (QPSK 3/4), 4 (16QAM 1/2), 2 (64QAM 2/3) — igual a `ceil((16+8·38+6)/n_dbps)`. Varrimento de ruído: 81/83/81/80/44/4/0 tramas para `noise` 0,05→0,90, sem uma única trama com FCS inválido em qualquer ponto.

**Docs.** `README_Semana07.md` reescrito para o assunto do guião (perguntas respondidas, as cinco etapas lidas do `lib/decode_mac.cc`, permutações calculadas, tabela de medições) e o Pluto condensado em anexo (§10). `week7/week7.md` reescrito com a mesma matéria em inglês, no molde da week1. Fica registada uma correção factual: o `decode_mac` desempacota **decisões duras** (`!!(byte & 1<<k)`), portanto os "soft-bits" atribuídos ao equalizador na semana 5 não existem neste recetor.

## v16 — FIR no lugar das médias móveis, e a demo deixa de congelar

**Pedido.** (i) O programa deixava de responder; (ii) o paper usa um **FIR**, não uma média móvel.

**Congelamento.** Não foi possível reproduzi-lo sem interface: as corridas headless da demo terminam normalmente (83–84 tramas em 10 s, zero excepções). O que ficou feito, depois de saber que ocorre **no GNU Radio Companion ao mexer nos sliders/chooser e no Stop/Run**: os 12 parâmetros `variable_qtgui_*` da demo passaram a `variable` simples. Um widget aplica a alteração a quente chamando setters dos blocos em execução — `set_noise_voltage` (`channel_model`), `set_algorithm` (`frame_equalizer`), `set_taps` (FIR) — e cada um toma o *mutex* do bloco que a thread do fluxo está a segurar: a janela fica à espera e o Windows mostra "não responde". Fica também um `blocks_throttle2` a `samp_rate` depois do canal, para o fluxo nunca correr acima da cadência do 802.11a/g (54 blocos, 40 ligações; 83–85 tramas em 10 s).

O **master** bloqueava pela mesma razão, e com um agravante: `nwin` era slider e passou a alimentar os taps dos FIR, ou seja cada movimento chamava `set_taps` num filtro de 48 taps com 20 Msps a correr. `nwin` e `threshold` passaram a variáveis de construção (edit + Stop → Run, como já estava documentado); o `Ganho RX` continua slider, por ser o único controlo com callback barato (`multiply_const::set_k`). `master_pluto.grc` e a demo do Pluto são regenerados a partir do master e ficam iguais. Clip: 74–75 tramas em 15 s, sem excepções. Fica registado que o `channel_model` **não** é uma fonte contínua — só acrescenta ruído às amostras que recebe —, pelo que entre tramas a cadeia está parada e o `throttle` não altera a contagem de tramas (81 antes, 83–84 depois). A causa do bloqueio continua por confirmar.

**FIR.** No `master.grc`, `ma_c` e `ma_p` deram lugar a `fir_c` (`filter.fir_filter_ccf`, `nwin*[1.0/nwin]`) e `fir_p` (`filter.fir_filter_fff`, `(nwin+16)*[1.0/(nwin+16)]`) — o bloco do fluxograma do artigo. Propagado ao `master_pluto.grc` (gerado), ao `make_pluto.py` (`DEMO_BLOCKS`) e à demo da semana 7. O `master.py` foi regenerado.

**É equivalente.** A 5 Msps, onde nenhuma das versões está limitada pela CPU, as contagens são iguais ao bit: clip 63 vs 63 tramas em 20 s (SNR 9,89823 vs 9,89881 dB), canal 6 28 vs 28 (8,75228 dB nos dois).

**Custa débito.** A 20 Msps a cadeia processa ~77 % das amostras que processava (clip: 77→59 tramas em 12 s, 188→145 em 24 s). Nas três gravações, 15 s: 837→**635** (canal 36), 65→**35** (canal 6), 1109→**767** (canal 100); clip 77–82→**74**. As tabelas do `README_MASTER.md` foram refeitas e o efeito explicado lá.

## v17 — errata da métrica ($c\to1$, não $0{,}75$) e constelação da demo

**O erro.** As entradas v1, v2, v7/v8 e v11 explicam o patamar de $c[n]$ como $N_{win}/(N_{win}+16)=0{,}75$ e justificam com isso a falha de `threshold ≥ 0,78`. Está mal: as duas somas são **médias** (taps `1/N`) e, para o STS (módulo constante, periódico de 16), $\lvert a\rvert\to A$ e $p\to A$ — **$c\to1$**, o máximo de Cauchy–Schwarz. O 0,75 compara uma soma de 48 amostras com uma média de 64, que nenhum dos dois FIR faz; a "verificação" da v11 (p99 0,72) era um script de recálculo com somas, não o fluxo.

**Medido no próprio fluxo** (`file_sink` na saída de `c[n]`): demo sintética p99 **0,997** (máx 1,009); clip no master p99 **0,915**, p95 0,53, mediana 0,13, máx **1,022** — o excesso sobre 1 vem de a janela de 64 amostras estar desalinhada 8 amostras da de 48.

**Consequência para o `threshold`** (clip, 15 s por ponto): 0,56 → 75 tramas · 0,70 → 67 · 0,80 → 73 · 0,90 → 82. Acima de 0,75 **deteta**; o que limita é o ruído a chegar ao limiar (~0,35) e o patamar real do clip (~0,9).

**Constelação da demo da semana 7.** Aparecia como um risco em Q≈0 porque o `qtgui_const_sink_x` estava em *Line 1 Style = Dots* com *Marker = None*: ligava cada símbolo +1 ao −1 seguinte com uma linha pontilhada. Passou a marcadores (círculos) e sem linha, como no master — agora vêem-se os dois aglomerados em I = ±1.

## v18 — um só master com as três fontes, contador no painel e fecho da janela

**Estado.** Um só `master.grc`, agora com a cadeia TX simulada **e** os três grupos de fonte
(simulado / ficheiro / Pluto) ligados ao mesmo `throttle`: troca-se com `D`/`E` no GRC, sem
voltar a ligar fios. `N_win`, `threshold` e `ganho` voltaram a ser sliders; ao contrário do que
a v16 receava, os callbacks não bloqueiam: medido com o fluxo a correr, `set_taps` (nos dois
FIR), `set_k` (no `c_escala`) e `set_noise_voltage` custam 0,00 s cada, e o `stop()` completo
leva 0,05 s.

**Bloco novo `rx_stats`.** `epy_block` com janela deslizante de 10 s: conta as tags
`wifi_start` à saída do `sync_short` e as mensagens `decode` com FCS ok, e publica detetadas,
descodificadas, PDR e tramas/s num `qtgui_number_sink` — o painel que a v16 dava como
impossível ("o GR 3.10.12 não traz `epy_block`"). O sink ficou com `autoscale`: em 10 s o canal
36 e o canal 100 passam das 100 tramas e o eixo fixo saturava.

**Fecho da janela.** O template `qt_gui` do GRC 3.10.12 gera um `main()` que acaba em
`qapp.exec_()` e **não** chama `stop()`/`wait()` — e as secções de snippet disponíveis
(`main_after_init`, `main_after_start`, `main_after_stop`, `init_before_blocks`) não têm nada
equivalente a "depois do exec". O `snippet` `fecho_seguro` da v13 existia mas nunca era
invocado; passou a estar ligado ao evento *Close* da janela e ao `aboutToQuit`, esconde a
janela, corre `stop`/`wait` num fio e termina o processo. Se o `stop` não acabar em 3 s, o
`faulthandler` grava a stack em `fecho_encravado.txt` e mata o processo, para o `Run` do GRC
nunca ficar preso.

**Defaults.** `input_file` a `recordings/clip_ch6_20msps.bin` (12 MB, o que viaja no repo) com
`rx_src` em `repeat: True`: o grupo ficheiro arranca com um *Run*. Antes apontava à `Sample3`
(544 MB, fora do git).

**Nota do canvas.** A fórmula $N_{win}/(N_{win}+16)$ voltou com a reconstrução do master;
substituída pela errata da v17 (no STS $c	o1$; no clip mede-se p99 0,92).

## v19 — captura legível no Wireshark e fecho sem mensagens

**O que estava mal na captura.** O `pcap` abria, mas as tramas saíam com o payload de teste
(`0x41`) cru: sem cabeçalho LLC/SNAP o Wireshark lia os primeiros bytes como LLC e mostrava
`DSAP 0x40 Group, SSAP 0x40 Response` em vez de `SNAP`. O `msg_strobe` passa a prefixar
`AA AA 03 00 00 00 88 B5` (OUI `00:00:00`, EtherType experimental `0x88b5`): a PSDU cresce 8 B
(24 + 8 + `payload_len`, 42 B com o default 10) e o `tshark` mostra `wlan → llc → snap` com
`PID 0x88B5`. O filtro `wlan.fc.type_subtype == 0x20` (*Data*) continua a valer.

**Caminho do ficheiro.** O `master.py` imprime no arranque `pcap: <caminho absoluto>`; o
`file_sink` escreve no diretório de trabalho e sem isso não se sabia que ficheiro abrir.

**Fecho.** Saiu o `faulthandler`/`fecho_encravado.txt` (podia falhar ao criar o ficheiro e
deixava um código de saída 1) e o `print` de erro: o *Close* esconde a janela, faz `stop`/`wait`
num fio e termina com `os._exit(0)`; um `Timer` de 2 s garante a saída mesmo que o `stop` prenda.
Verificado em `offscreen`: fecha em ~3 s com código 0, sem traceback e sem ficheiro de
diagnóstico.

**Limpeza.** Saíram da pasta `Master/`: `tools/make_pluto.py` (gerava os `.grc` do Pluto, que já
não existem), os `master_pluto.grc`/`master_file_source.grc`/`master_simulated.grc` e o
`master_ficheiro.py` gerado deles, o `.t/` (pastas vazias do diálogo do GRC), os `__pycache__/` e
o `cdig_80211a.pcap` (resultado, recriado a cada corrida). Ficaram: `master.grc` (fonte),
`master.py` + `master_rx_stats.py` (gerados), `README`/`CHANGELOG`, `run.*`/`setup.*`,
`tools/point_input.py`, `wireshark_live.py` (opcional) e `recordings/`.

## v20 — out of the box: fonte explícita, caminhos fixos e o `rx_stats` revisto

**Arranque legível.** O `master.py` imprime três linhas antes de arrancar: `entrada (ficheiro):`
(o caminho absoluto do clip e um aviso se não existir), `fonte:` (simulado / ficheiro / Pluto,
detetado por `hasattr` — o GRC não instancia os blocos dos grupos desativados) e `pcap:` (o
ficheiro que o Wireshark deve abrir). E muda para a sua própria pasta no arranque (snippet
`entrada`, secção `init_before_blocks`), por isso os caminhos relativos do `input_file` e do
pcap resolvem sempre no mesmo sítio, venha o `Run` de onde vier.

**Ganho do grupo ficheiro.** O `gain_rx` passa a aplicar `100 × ganho`: o clip vem com amplitude
~10⁻³ e com o slider em 1 (o valor do simulado) o `|rx|` ficava colado ao zero. Agora o mesmo
slider serve os dois grupos sem mexer — 1 → 1 no simulado, 1 → 100 no ficheiro.

**`tools/point_input.py`.** Guarda caminho **relativo** para ficheiros dentro de `Master/` (o
`.grc` deixa de ficar preso à máquina) e não reescreve nada quando o `input_file` já aponta para
o mesmo sítio; o `setup` pode chamá-lo à vontade.

**`rx_stats` revisto.** `time.monotonic()` em vez de `time.time()` (o relógio do sistema pode
saltar), taxa dividida pelo tempo **realmente decorrido** (não espera 10 s pela janela cheia),
`tag_key` configurável (deixa de estar preso ao `wifi_start`) e docstring a dizer que as
amostras só servem de relógio.

Verificado (tudo em `offscreen`, mais leve que com as janelas abertas — estes números não se
comparam com a tabela de 15 s do README): `grcc` rc = 0; fonte simulada 12 tramas em 8 s (o
`interval` de 500 ms dá 2 tramas/s); fonte ficheiro, em variante temporária com os grupos
trocados, 81 tramas em 10 s e pcap de 3507 B; corrida a partir de outra pasta escreve o pcap em
`Master/`; `point_input.py` idempotente.

## Dívida técnica e próximos passos (S7+)

| Item | Impacto | Esforço |
|---|---|---|
| ~~Guarda na divisão de $c[n]$ ($p<\epsilon$)~~ | resolvido na v11 com `p_eps` (+1e-9) | — |
| ~~`N_win` aplicável a quente~~ | resolvido na v18: slider com `set_taps` a quente, 0,00 s de bloqueio medidos | — |
| Radiotap no pcap | métricas físicas no Wireshark | médio |
| `decode_mac` desmontado em blocos (desinterleaver, Viterbi, descrambler) | experimentação real de algoritmos | alto (C++/GRC) |
| Reamostragem/AGC na cadeia de receção | robustez com Pluto | médio |

## Histórico de versões do repositório

```
v1  cadeia Schmidl & Cox + TX/RX simulado (S1)
v2  sync_short + tags + sliders de threshold/ganho (S2)
v3  sync_long + delay + sonda do LTS + CFO injetado (S3)
v4  FFT + equalizer + constelações + MCS/algoritmo (S4)
v5  decode_mac + metadados + pcap (S5)
v6  parse_mac + Socket PDU 52001 + painel completo (S6)
v7  simplificacao final: constelacao pos-equalizer + 6 parametros
v8  envelope do sinal recebido + c[n] + constelacao com marcadores + payload 10-100 B + throttle
v9  ruido 0-1.0 (atravessa o penhasco) + nota de SNR medida + matriz de experiencias verificada
v10 gravacoes reais (file source) + Janela/Threshold/Ganho + pcap corrigido + setup/run
v11 verificacao face ao paper + guarda da divisao em c[n] + gama util do threshold + run robusto
v12 canvas simplificado (6 notas) + master_pluto.grc gerado + semana 7 (Pluto)
v13 layout sem sobreposicoes + readings completas na pasta + limpeza + make_pluto corrigido
v14 um so master (master.grc + master_pluto gerado) e uma demo; fim das copias na semana 7
v15 semana 7 = descodificar o payload (demo nova, medicoes de n_sym e de ruido); Pluto em anexo
v16 FIR (fir_filter) no lugar das medias moveis + throttle na demo da semana 7
v17 errata da metrica (teto 1, nao 0,75) + constelacao da demo com marcadores
v18 um so master com 3 fontes (D/E), bloco rx_stats no painel, fecho da janela seguro
v19 pcap com LLC/SNAP (SNAP legivel no Wireshark) + caminho do pcap impresso + fecho sem mensagens
v20 out of the box (banner de arranque, pasta do master, gain_rx x100) + rx_stats revisto
```
