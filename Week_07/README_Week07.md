# Semana 7 — Descodificar o payload: demodulação, de-interleaving e de-scrambling

> **CDIG 2025/26 · Projeto SDR · recetor OFDM IEEE 802.11a/g/p em GNU Radio**
> Base: guião da semana 7 (*Work through decoding the payload*, secção 2.8) + Bloessl *et al.* (SRIF'13) + `lib/decode_mac.cc` do `gr-ieee802-11`
> Flowgraphs: [`demo_s7_decode_payload.grc`](demo_s7_decode_payload.grc) · [`../Master/master.grc`](../Master/master.grc)
> Wiki (EN): [`week7/week7.md`](week7/week7.md)

Até à semana 6 o PDU aparecia no fim da cadeia e aceitávamos que estivesse certo. Esta semana abrimos o `OFDM Decode MAC` e seguimos o payload ao nível do bit: **como 48 números por símbolo se transformam em decisões, como essas decisões são baralhadas de volta e como o recetor adivinha o estado do *scrambler* que o transmissor nunca lhe disse**.

A demonstração é de simulação (como as das semanas 5 e 6): o `mac_tx` gera tramas conhecidas, o canal é uma soma de ruído, e o mesmo recetor do master descodifica-as. Não é preciso hardware nem gravação.

---

## 1. As perguntas do guião, respondidas aqui

| Pergunta do guião | Resposta curta | Onde se vê |
|---|---|---|
| Quais são os blocos abstratos dentro do `OFDM Decode MAC`? | demapper (48 subportadoras → bits), *de-interleaver*, Viterbi com *depuncturing*, *descrambler*, CRC-32 e montagem do PDU | §2 |
| Quantos símbolos de constelação são demodulados de uma vez? Porquê? Pode mudar-se? | **um** símbolo OFDM (48 subportadoras) por chamada; a trama só é descodificada quando os `n_sym` chegaram todos. Não há `setter`: o número sai do SIGNAL, não de um parâmetro | §3, §7 |
| Qual é o processo de demodulação? Entrada e saída? | entra `byte vlen 48` (bits empacotados, um byte por subportadora), sai um PDU com a MPDU em bytes | §3 |
| O que é *de-interleaving*? | a inversa da eq. 17 do 802.11a: cada bit volta à posição que tinha antes do *interleaver* do transmissor | §4 |
| O que é *scrambling*/*descrambling*? Porquê? | multiplicação por um LFSR (`x⁷+x⁴+1`) para branquear os dados; sem ela há longas sequências de zeros e o espetro fica com raias | §5 |
| Como se descodifica sem saber o estado inicial? | os 7 primeiros bits da PSDU **são** o estado: o SERVICE vai a zero, logo os primeiros bits recebidos são o próprio *feedback* | §5 |
| Que campos da trama são usados? | LENGTH/RATE do SIGNAL (`frame bytes`, `encoding`) e o FCS de 4 bytes | §3, §6 |

---

## 2. O que está dentro do `OFDM Decode MAC`

O bloco tem uma assinatura de entrada de **48 itens** (uma trama OFDM depois da FFT e do equalizador) e nenhuma saída de stream — só uma porta de mensagens `out`:

```
eq ──► 48 bytes/símbolo ──► [ demapper ]──► bits
                              [ de-interleaver ]        (eq. 17, inversa)
                              [ Viterbi + depuncturing ] (K=7, 1/2, R=2/3, 3/4)
                              [ descrambler ]           (LFSR x^7+x^4+1, seed dos 7 primeiros bits)
                              [ CRC-32 / FCS ]          (resto 0x2144DF1C)
                                     │
                                     └──► PDU (MPDU sem FCS) + metadados (encoding, snr, csi, …)
```

Cinco coisas que só se percebem lendo o código (`lib/decode_mac.cc`):

1. **Um símbolo de cada vez.** Cada item de entrada tem 48 amostras; o bloco copia-as para `d_rx_symbols[copied*48]` e incrementa `copied`. Quando `copied == n_sym`, chama `decode()` e processa **a trama inteira de uma vez**.
2. **`n_sym` vem do SIGNAL**, não de um parâmetro: `n_sym = ceil((16 + 8·psdu + 6) / n_dbps)`, com `psdu` = `frame bytes` da tag do equalizador e `n_dbps` do encoding. É por isso que não há nada para "mudar" no bloco — muda-se a trama (payload/MCS) e o número segue.
3. **A demultiplexação não tem métricas moles.** `d_rx_bits[…] = !!(d_rx_symbols[i] & (1 << k))`: um byte por subportadora com `n_bpsc` bits empacotados (BPSK 1, QPSK 2, 16QAM 4, 64QAM 6). O Viterbi deste recetor trabalha com decisões **duras**.
4. **O FCS é verificado aqui**, não no MAC: `crc_32.process_bytes(out_bytes + 2, psdu_size)` e comparação com o resto `558161692` (= `0x2144DF1C`). Se falhar, `checksum wrong -- dropping` (só visível com `debug=True`) e a trama não sai.
5. **O PDU publicado tem `psdu_size − 4` bytes**: os 2 do SERVICE e os 4 do FCS ficam de fora.

---

## 3. Demodulação: de 48 subportadoras a bits

O equalizador entrega 48 valores por símbolo, um por subportadora de dados. Cada valor já é **um índice de constelação**, não um ponto complexo:

| Encoding | bits/subportadora (`n_bpsc`) | bits codificados por símbolo (`n_cbps`) | bits úteis por símbolo (`n_dbps`) |
|---|---|---|---|
| BPSK 1/2 | 1 | 48 | 24 |
| QPSK 1/2 | 2 | 96 | 48 |
| QPSK 3/4 | 2 | 96 | 72 |
| 16QAM 1/2 | 4 | 192 | 96 |
| 64QAM 2/3 | 6 | 288 | 192 |

O `decode_mac` desempacota os `n_bpsc` bits de cada byte, símbolo a símbolo, e junta-os em `d_rx_bits` (`n_sym × n_cbps` bits). A conversão é puramente combinatória — não há integração nem filtro: a decisão já foi tomada no equalizador, aqui só se separam os bits.

**Quantos de uma vez, e porque não se muda.** A unidade de trabalho é **um símbolo OFDM** (48 subportadoras), porque é esse o `vlen` da assinatura e porque os 48 subportadoras de um símbolo partilham o mesmo equalizador e a mesma estimativa de fase. O que se pode mudar é o *tamanho da trama*: com `payload_len = 10` (PSDU 38 B) e BPSK 1/2 são 14 símbolos; com 64QAM 2/3 são 2 (§7).

---

## 4. De-interleaving

O transmissor baralha os bits codificados para que uma rajada de erros no tempo/frequência não caia toda em bits consecutivos do código convolucional. O 802.11a define duas permutações em cascata, por símbolo, com `s = max(n_bpsc/2, 1)`:

```
first[j]  = s·(j/s) + ((j + floor(16j/n_cbps)) mod s)
second[i] = 16i − (n_cbps−1)·floor(16i/n_cbps)
```

O recetor aplica a **inversa**: `out[i·n_cbps + second[first[k]]] = in[i·n_cbps + k]` — a mesma fórmula, com os índices trocados de lado, símbolo a símbolo. Para BPSK 1/2 (`n_cbps = 48`, `s = 1`) e QPSK 1/2 (96, `s = 1`), o mapeamento dos primeiros bits é:

| k | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| BPSK 1/2 → posição | 0 | 16 | 32 | 1 | 17 | 33 | 2 | 18 | 34 | 3 |
| QPSK 1/2 → posição | 0 | 16 | 32 | 48 | 64 | 80 | 1 | 17 | 33 | 49 |

As duas permutações são **bijectivas** para os oito MCS (48/48, 96/96, 192/192, 288/288 posições distintas, verificado em Python): nenhum bit se perde, é só ordem. E é por isso que o de-interleaving é o passo mais fácil de "quebrar" sem dar erro de compilação — se a ordem estiver errada, o Viterbi recebe bits baralhados e o FCS falha em **todas** as tramas.

O campo SIGNAL tem o seu próprio *de-interleaver* de 48 posições fixas (`interleaver_pattern` no `frame_equalizer`), porque o SIGNAL vai sempre a BPSK 1/2 e só tem um símbolo.

---

## 5. De-scrambling: adivinhar o LFSR sem o receber

O *scrambler* do 802.11a é um LFSR de 7 bits com polinómio `x⁷ + x⁴ + 1`:

```
feedback = b6 XOR b3
saída    = feedback XOR bit_de_dados
estado   = ((estado << 1) AND 0x7E) OR feedback
```

Serve para branquear o payload: dados de utilizador têm muitos zeros e padrões, o que produziria raias no espetro e problemas de sincronismo no AGC. O estado inicial é pseudo-aleatório e **não está em nenhum campo da trama**.

Como se recupera? O 802.11a obriga aos primeiros 16 bits da PSDU (o SERVICE) a serem **zero**. Então, para os primeiros 7 bits, `saída = feedback XOR 0 = feedback`: os bits que chegam *são* o estado do LFSR. O código faz exatamente isso:

```cpp
for (int i = 0; i < 7; i++)
    if (decoded_bits[i]) state |= 1 << (6 - i);   // seed = primeiros 7 bits
out_bytes[0] = state;                              // guarda o seed recuperado
for (int i = 7; i < psdu_size*8 + 16; i++) { ... } // LFSR a partir do bit 7
```

Ou seja: o transmissor escolhe um seed, o reector lê-o do ar, e ambos percorrem o mesmo LFSR. Não há negociação nem campo de controlo — só a garantia de que os primeiros bits são zero.

---

## 6. FCS: a última porta

Depois do *descrambler*, o bloco calcula CRC-32 sobre `psdu_size` bytes (SERVICE excluído) e compara com o resto constante `0x2144DF1C`. É a única verificação de integridade do payload: se um único bit sair errado do Viterbi, a trama é descartada inteira. Consequência prática: **a taxa de tramas erradas no pcap é zero por construção** — o pcap só vê o que passou no CRC.

---

## 7. A demo: `demo_s7_decode_payload.grc`

54 blocos. Metade é o transmissor simulado das semanas 5/6 (`mac_tx` → `mapper` → `ifft` → `cp` → canal com ruído); a outra metade é o recetor completo do master, com o `decode` no fim, `msg_dbg` para ver o PDU e `pcap` para o Wireshark. Quatro notas no canvas acompanham as quatro etapas.

Um `throttle` a `samp_rate` fecha a cadeia depois do canal, como no master: garante que o fluxo nunca corre acima da cadência do 802.11a/g. O `channel_model` **não** é uma fonte contínua (só soma ruído às amostras que recebe), por isso entre tramas a cadeia está parada — o `throttle` não muda a contagem de tramas (81 → 83–84 em 10 s). Se a interface bloquear numa sessão longa, o primeiro suspeito é o `msg_dbg`: despeja o dicionário do PDU (com os 48 `csi`) por trama, e a consola cresce sem limite.

**Sem sliders nem choosers, de propósito.** Os 12 parâmetros são `variable` simples (`nwin`, `threshold`, `min_plateau`, `noise`, `gain`, `payload_len`, `interval`, `pad_tail`, `encoding`, `sync_length`, `delay`, `algo`). Com `variable_qtgui_range`/`chooser`, o GRC aplica cada alteração a quente chamando setters dos blocos que estão a correr — `set_noise_voltage` no `channel_model`, `set_algorithm` no `frame_equalizer`, `set_taps` nos FIR — e esses setters tomam o *mutex* do bloco, que a thread do fluxo está a segurar. Foi exactamente isso que bloqueou a janela ao arrastar sliders e ao Stop/Run no GNU Radio Companion: o padrão desta demo (e do master, para `nwin` e `threshold`) é **editar e correr**.

```bash
# Linux
grcc -o /tmp/s7 Semana_07/demo_s7_decode_payload.grc && python /tmp/s7/demo_s7_decode_payload.py
# Windows
grcc -o .tmp\s7 Semana_07\demo_s7_decode_payload.grc; python .tmp\s7\demo_s7_decode_payload.py
```

### 7.1 O que se observa

1. **Na consola, por trama**: `decode_mac :info: encoding: 0 - length: 38 - symbols: 14` e `parse_mac :info: length: 34`. O primeiro número é o `n_sym` que o SIGNAL anunciou (o mesmo que o bloco espera acumular); o segundo é a MPDU já sem FCS.
2. **No `msg_dbg`**: o dicionário do PDU com `frame bytes 38`, `encoding`, `snr`, `frequency offset`, `beta` e **`csi` com 48 complexos** — a estimativa de canal por subportadora que o equalizador anexou (é o que uma semana 8 pode usar para *beamforming*/CSI).
3. **Na constelação**: 48 pontos por símbolo, com a estrutura do MCS escolhido em `encoding`.
4. **No `cdig_80211a.pcap`**: tramas de 34 bytes (`frame.len = 24 B de MAC + 10 B de payload`), já sem FCS, com o payload repetido (`0x41` = `'A'`).
5. **No `c[n]`**: a métrica da semana 1 a funcionar como gatilho da cadeia toda.

### 7.2 Medições feitas (10 s por ponto, `payload_len = 10`, PSDU 38 B)

Mudar `encoding` (0–7, editado no GRC) e voltar a correr muda o número de símbolos — e o recetor acompanha sozinho, porque lê `n_sym` do SIGNAL:

| `encoding` | MCS | `n_sym` | tramas em 10 s | FCS inválido |
|---|---|---|---|---|
| 0 | BPSK 1/2 | **14** | 81 | 0 |
| 2 | QPSK 1/2 | **7** | 78 | 0 |
| 3 | QPSK 3/4 | **5** | 79 | 0 |
| 4 | 16QAM 1/2 | **4** | 81 | 0 |
| 6 | 64QAM 2/3 | **2** | 81 | 0 |

Confere com a fórmula: `ceil((16 + 8·38 + 6)/24) = 14`, `/48 = 7`, `/72 = 5`, `/96 = 4`, `/192 = 2`.

Varrimento de ruído (BPSK 1/2, 10 s cada) — mostra onde o *link* cai, não onde o descodificador se engana:

| `noise` | 0,05 | 0,30 | 0,45 | 0,60 | 0,70 | 0,80 | 0,90 |
|---|---|---|---|---|---|---|---|
| tramas | 81 | 83 | 81 | 80 | 44 | 4 | 0 |
| `snr` reportado | ~26 dB | ~20 dB | ~13 dB | ~5,6 dB | — | — | — |

A 0,9 o detetor ainda não abre; a 0,6 ainda se descodificam 80 tramas em 10 s. Não apareceu **nenhuma** trama com FCS inválido em nenhum ponto: ou a trama passa inteira, ou nem chega a ser montada.

---

## 8. Limitações observadas

- **Decisões duras.** O `decode_mac` perde a confiança do equalizador ao desempacotar os bits (`!!(byte & 1<<k)`). É o ponto onde se ganhariam os ~2 dB discutidos na semana 5 — mas exige um Viterbi com métricas moles, que este bloco não tem.
- **Descodifica a trama toda de uma vez**, sem decodificação incremental nem paragem antecipada: um payload de 1500 B a BPSK 1/2 são ~500 símbolos acumulados antes de qualquer resultado.
- **Um erro de bit mata a trama** (CRC-32 inteiro), o que torna a taxa de tramas do pcap uma medida conservadora.
- **O seed do scrambler é assumido, não estimado**: se o transmissor não respeitar os 16 bits de SERVICE a zero (não conforme), nada descodifica.
- **Só 802.11a/g/p**: sem HT/VHT, sem LDPC, sem agregação.
- A experiência de **rajada** (erros contíguos antes/depois do de-interleaving) não é possível neste flowgraph: o *interleaver* do transmissor está dentro do `mapper` e não tem interruptor.

---

## 9. Verificação

| Passo | Como | Resultado |
|---|---|---|
| Compila | `grcc -o /tmp/s7 Semana_07/demo_s7_decode_payload.grc` | rc = 0 (54 blocos, 40 ligações) |
| Corre | `python demo_s7_decode_payload.py` | 78–83 tramas em 10 s, `pdu length = 34`, 0 excepções |
| Muda de MCS | editar `encoding` (0–7) e correr | `n_sym` = 14/7/5/4/2, tabela §7.2 |
| FCS | nenhuma trama inválida no pcap | 0 descartes |
| Master | `bash Master/run.sh` | inalterado: 77–82 tramas em 12 s no clip |

Os números de §7.2 foram medidos nesta máquina, com o demo gerado pelo `grcc` e corrido sem interface (`QT_QPA_PLATFORM=offscreen`, 10 s por ponto).

---

## 10. Anexo: pôr o recetor no ar (PlutoSDR)

Fora do guião desta semana, a variante de hardware está dentro do próprio master: o grupo `pluto` do [`../Master/master.grc`](../Master/master.grc) (`PlutoSDR Source`, fc32 a 20 Msps, com `pluto_gain`) liga-se ao mesmo `throttle` e troca-se com `D`/`E` no GRC, sem ficheiro à parte. É o material da semana 8 (interoperabilidade com um AP real); a descodificação do payload é a mesma dos §2–§6.

| Parâmetro do `PlutoSDR Source` | Valor | Porquê |
|---|---|---|
| `samplerate` | `20e6` | a cadência do 802.11a/g de 20 MHz (e das gravações) |
| `frequency` | `2437e6` (canal 6) | canal das gravações de referência; muda-se a correr |
| `bandwidth` | `20e6` | filtro analógico à largura do canal |
| `gain1` | `slow_attack` | AGC do Pluto; `manual` + `manual_gain1` para comparar níveis |
| `buffer_size` | `32768` | amostras por buffer; subir se o USB perder amostras |
| `type` | `fc32` | o recetor espera complexo float32 |

A 20 Msps em `fc32` são 160 MB/s: exige **USB 3** (ou Ethernet no Pluto+). Em USB 2 o Pluto entrega ~4–5 Msps e a consola enche-se de `O` (*overflow*); aí baixa-se a `samplerate` para 10e6 — o detetor continua, mas o lag de 16 deixa de corresponder a 0,8 µs.

| Sintoma | Causa provável | Correção |
|---|---|---|
| `Unable to create context` | Pluto não enumerado / libiio em falta | `iio_info -s`; instalar libiio; URI `usb:` ou `ip:192.168.2.1` |
| `O` a cada segundo | USB 2 ou `buffer_size` pequeno | baixar `samplerate`, subir `buffer_size`, porta USB 3 |
| `c[n]` sempre a 0,9 | DC offset do Pluto a saturar `p[n]` | `bbdc` e `rfdc` ligados (já vêm por omissão) |
| Nada descodifica mas há sinal | canal errado, ou tráfego 802.11n/ac | o recetor é **a/g/p** |
| `snr` muito baixo | ganho manual a mais (satura) ou a menos | começar em `slow_attack` |

Sem Pluto ligado o `master_pluto.grc` **não arranca** (o `iio` falha ao abrir o dispositivo): para ficheiros usa-se o `Master/master.grc`. Para guardar uma captura do ar e estudá-la depois, `PlutoSDR Source` → `File Sink` (complex64) — 30 s a 20 Msps são 4,8 GB — e depois apontar o `input_file` com `Master/tools/point_input.py`.
