# CHANGELOG — flowgraph *master* (v1 → v6)

> **CDIG 2025/26 · Projeto SDR · recetor OFDM IEEE 802.11a/g/p em GNU Radio**
> Versão de referência: GNU Radio **3.10.12** + `gr-ieee802-11` (build 2025-09) + `gr-foo`
> Todos os ficheiros desta pasta compilam com `grcc` (0 erros) e foram executados 10 s cada em modo headless, **sem hardware** (cadeia TX+RX simulada), sem erros de runtime.

> **Versão única.** Esta pasta entrega apenas o fluxo final — `Master/master.grc`. As versões intermédias (v1–v5) foram removidas do repositório; fica aqui o registo do que cada uma acrescentou.

## Como usar

```bash
grcc -o /tmp/out Master/master.grc     # valida e gera o .py
gnuradio-companion Master/master.grc   # abre no GRC
```

Cada versão é **autónoma**: inclui transmissor 802.11a, canal, recetor e instrumentação. Não há dependências de ficheiros externos nem de periféricos. Para trabalhar com o Pluto, substituir o bloco `channel` (saída do `gain_block`) pela fonte `iio_pluto_source` já usada no projeto original — os parâmetros de amostragem são os mesmos (20 Msps).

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
| `Ruido` | sinal RX mais grosso; c[n] com patamar mais curto/baixo; constelação mais espalhada; a partir de ~0,5 (BPSK) as tramas desaparecem |
| `Ganho RX` | amplitude do sinal RX; a constelação e c[n] **não** mudam (detetor normalizado) |
| `CFO` | constelação roda e fecha em círculo quando o CFO residual passa o que o piloto corrige |
| `Threshold` | acima de 0,75 (teto = N_win/(N_win+16)) o c[n] nunca dispara e a constelação esvazia |
| `Equalizador` | LS/LMS/COMB/STA — muda a dispersão dos aglomerados |
| `Payload (B)` | tramas mais longas no RX (`psdu_len` nas tags e no pcap); 10–100 B descodificam, acima de ~140 B a cadeia aborta (ver acima) |

**Contagem de tramas.** Não há no GR 3.10 um bloco de contador com saída para o painel (nem `epy_block` nesta instalação); conta-se pelas linhas `pdu length` na consola (`python3 -u master.py`) ou pelo número de pacotes do `cdig_80211a.pcap`.

---

## Dívida técnica e próximos passos (S7+)

| Item | Impacto | Esforço |
|---|---|---|
| Guarda na divisão de $c[n]$ ($p<\epsilon$) | evita `nan` em silêncio | baixo (bloco `python` ou `divide` com clamp) |
| `N_win` aplicável a quente | varrimento sem reiniciar | médio (bloco próprio com `set_taps`) |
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
```
