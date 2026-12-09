# Resultados

Todos os números desta página são do caso IEEE 13 como o repositório o gera, com
o regulador nas derivações da previsão e um cenário por prosumidor. O resultado
elétrico é o mesmo com a rede de comunicação do projeto ou com a entrega ideal
entre os agentes. Para refazê-los, use os comandos abaixo.

```bash
./run.sh centralizado && ./run.sh market && ./run.sh figuras                       # por fase
MARKET_FASE=0 ./run.sh centralizado && MARKET_FASE=0 ./run.sh market && MARKET_FASE=0 ./run.sh figuras   # por barra
```

As contagens são de leituras barra-fase-intervalo nas 32 fases de carga e de
passagem do alimentador (a subestação fica de fora), ao longo dos 96 intervalos
do dia. A faixa do mercado é de 0,97 a 1,03 pu, e a contagem da faixa A da ANSI
C84.1, de 0,95 a 1,05 pu, inclui também as fases da subestação.

## A co-simulação

A passada base executa a programação que os prosumidores propõem, sem
mecanismo algum. A negociada executa a programação acordada e, a cada 15 min, a
fase de operação sobre a demanda realizada. Nas duas, a rede elétrica é
resolvida pelo fluxo de potência do OpenDSS.

| Formulação | Passada | > 1,03 pu | < 0,97 pu | fora da ANSI A | rodadas |
|---|---|---:|---:|---:|---:|
| por barra (`MARKET_FASE=0`) | base | 472 | 65 | 95 | |
| | negociada | 134 | 18 | 3 | 48 |
| por fase (padrão) | base | 522 | 96 | 105 | |
| | negociada | 9 | 28 | 0 | 42 |

A formulação por barra atende ao critério que ela própria usa, já que na média
das fases a passada negociada não tem nenhuma leitura acima de 1,03 pu. A média,
porém, não mostra 134 leituras de fase acima do limite, concentradas na fase B
(646, 645, 634, 675, 671) e na fase A da 634, ao longo do dia todo. Por fase, o excesso cai para 9 leituras, nenhuma
acima de 1,031 pu, e nenhuma leitura sai da ANSI A.

A subtensão residual cresce de 18 para 28 leituras, quase todas na fase C do
fim do ramal 684-611 (611, 684), à noite e no começo da manhã. A menor tensão é
0,961 pu, dentro da faixa A. Essa subtensão aparece na formulação por fase e
ficava de fora na formulação por barra, que monitora apenas a média.

As linhas de base das duas formulações não são iguais porque a proposta do
prosumidor é aplicada de forma diferente, como carga equilibrada na barra, na
formulação por barra, e dividida igualmente entre as portas, na formulação por
fase.

=== "Por fase"

    ![Tensão por fase na operação](assets/resultados/tensao_operacao_por_fase.png)

    Tensão de cada fase de cada barra ao longo do dia, na fase de operação da
    formulação por fase.

=== "Por barra"

    ![Tensão média na operação](assets/resultados/tensao_operacao_por_no.png)

    O mesmo gráfico na formulação por barra, que mostra a média das fases, com
    (a) o dia e (b) e (c) as janelas de maior sobretensão e de maior subtensão.
    A média não passa de 1,03 pu, embora as fases individuais passem.

## O preço sombra por fase

Com a análise por fase, o λ deixa de ser uma superfície barra × tempo e passa a
ser três, uma por fase, cada uma só com as barras que têm aquela fase.

![Preço sombra por fase](assets/resultados/preco_sombra_por_fase.png)

Os vales mais profundos, de −700 a −1.000, aparecem ao meio-dia, nas barras em
que a geração fotovoltaica mais excede a carga, onde o DSO precisa que o
armazenamento absorva energia. O λ está na unidade de `Ck` vezes potência, sem
conversão para moeda (ver [O modelo de mercado](explanation/market-model.md)).

## A negociação centralizada

A negociação centralizada aplica a mesma decomposição dual sobre a previsão,
sem agentes nem Mosaik. O fluxo de potência não linear é verificado com as
derivações do regulador fixadas pela previsão.

| Formulação | > 1,03 pu | < 0,97 pu | fora da ANSI A | rodadas | energia deslocada |
|---|---:|---:|---:|---:|---:|
| por barra | 151 | 18 | 1 | 48 | 6.903 kWh |
| por fase, inversor de quatro fios | 9 | 28 | 0 | 42 | 7.527 kWh |
| por fase, inversor de três fios | 5 | 26 | 0 | 63 | 8.987 kWh |

Corrigir por fase custa 9% mais energia deslocada que corrigir a média, e
converge em menos rodadas. Com o inversor de três fios
(`MARKET_DISPOSITIVO=equilibrado`), o excesso cai um pouco mais, mas exige 19% mais energia que
o de quatro fios para o mesmo efeito, porque uma injeção igual nas três fases
altera também as fases que já estavam dentro da faixa. Na co-simulação, o de três
fios fica em 11 leituras acima e 26 abaixo, sem sair da ANSI A, e leva 63
rodadas contra 42.

As rodadas são as do critério de parada relativo (`MARKET_EPS_REL = 1e-3`, ver
[O modelo de mercado](explanation/market-model.md)). Com o critério absoluto da tese, eram 81, 66
e 108, para as mesmas contagens de tensão.

## Sobre a rede 6TiSCH

Com `NET_BACKEND=omnet`, o padrão, cada mensagem sai do simulador dos agentes
pelo Mosaik, passa pelo simulador de comunicação e é levada pelo OMNeT++ através
da rede 6TiSCH, com 5 *cells* por enlace. O resultado elétrico é o mesmo da
entrega ideal, com 42 rodadas, 9 leituras acima de 1,03 pu, 28 abaixo de 0,97 e
nenhuma fora da faixa A. Na execução de 07/12/2026, 8 das 2.991 mensagens se
perderam, todas no enlace do prosumidor 652, o mais distante do concentrador,
na coleta de medições do primeiro ciclo da operação, e todas foram recuperadas
pela retransmissão. Nenhuma se perdeu na negociação. O despacho da programação
acordada, por FIPA-Subscribe, faz parte do tráfego, já que o DSO publica ao
concentrador, que publica aos 10 prosumidores, e as confirmações retornam pelo
mesmo caminho.

Na negociação, as mensagens do DSO, do concentrador e do agente de mercado com
λ e programação por porta têm de 11 a 34 kB, e o ciclo 3 de cada rodada gastou
de 190 a 216 s de rede, dentro do orçamento de 300 s em todas as 42 rodadas.
Somadas, são 2,3 h de rede até a convergência da negociação do dia seguinte. O
despacho mais lento, o da barra 634, levou 470 s. Na fase de operação as
mensagens têm mediana de 48 bytes e chegam em até 12 s.

### De onde vem esse tempo

O atraso corresponde ao que o escalonamento TSCH prevê. Com 5 *cells* por
enlace num *slotframe* de 4,04 s, um enlace transmite um quadro de 127 bytes a
cada 0,81 s (cerca de 157 B/s), e uma mensagem de 24 kB, com 190 quadros, leva
154 s num salto, que é a mediana medida. O backend `lossy` transmite a 50 kbps
contínuos, cerca de quarenta vezes mais, e por isso não serve de comparação
direta. A escolha das 5 *cells* está em
[Quantas cells por enlace](explanation/communication-network.md#quantas-cells-por-enlace).

Duas variações (por fase, quatro fios, 07/12/2026) separam o efeito do rádio do
efeito do caso, e nas duas o resultado elétrico é idêntico ao da entrega ideal.

| Variação | Ciclo 3 por rodada | Despacho, maior atraso | Co-simulação |
|---|---|---|---|
| 6TiSCH, padrão (5 *cells*) | 190 a 216 s | 470 s | 3,5 min |
| subestação por cabo (`TSCC_SUBESTACAO=cabo`) | 1 ms | 318 s | 2,5 min |
| 2 *cells* e tamanhos declarados da referência (`NET_MESSAGE_SIZE=declarado`) | 19 a 26 s | | 4 min |

No IEEE 13 o concentrador fica no transformador da subestação, na mesma
coordenada do DSO e do agente de mercado, e todo o tráfego dos ciclos 2 e 3
acontece entre esses três. A configuração padrão mantém essa troca pelo rádio,
como na tese. Com a subestação por cabo, a mensagem mais lenta que resta no
rádio é o despacho, porque o concentrador envia a cada prosumidor a programação
inteira (24 kB), embora cada um use só as próprias portas. Com os tamanhos que a
referência declarava, de 1.000 a 1.500 bytes, até 2 *cells* bastam, e o que pede
mais *cells* é o tamanho real das mensagens da negociação por fase.

Com o backend `lossy` a 1% e 5% de perda (e `MARKET_ROUND_TIMEOUT=3`), a
negociação converge nas mesmas 42 rodadas, com 3 e 18 retransmissões, e o
resultado elétrico é idêntico ao da entrega ideal. Esse teste revelou uma falha,
já corrigida, em que a primeira troca da verificação de operação (AM para AD)
não era retransmitida, de modo que, com 5% de perda, 8 das 95 janelas ficavam
sem correção.

### Comparação de redes: número de cells da 6TiSCH e Wi-SUN FAN

A comparação usa o mesmo cenário (por fase, quatro fios, 07/12/2026, semente 0,
62 enlaces) e o mesmo rádio da tese (IEEE 802.15.4g a 0 dBm, mesmo modelo de
propagação e mesma regra de enlace). Em todas as linhas que fecham, a
negociação converge em 42 rodadas e o resultado elétrico é idêntico ao da entrega
ideal, tensão a tensão. Na 6TiSCH e no Wi-SUN a 50 kbps não há perda na
negociação, e as perdas da tabela, todas da operação, são recuperadas pelo
reenvio. O Wi-SUN a 150 kbps tem perdas também na negociação, descritas abaixo.

| Rede (`TSCC_CANAL`, parâmetro) | Ciclo 3 por rodada | Rodadas acima de 300 s | Rede somada na negociação | Despacho, maior atraso | Operação, maior atraso | Perdas | Co-simulação |
|---|---|---|---|---|---|---|---|
| 6TiSCH, 1 *cell* | 945 a 1.080 s | 42 | 11,6 h | 2.319 s | 44 s | 9 | 3,8 min |
| 6TiSCH, 2 *cells* | 472 a 541 s | 42 | 5,8 h | 1.168 s | 24 s | 5 | 2,7 min |
| 6TiSCH, 3 *cells* | 315 a 361 s | 42 | 3,9 h | 781 s | 17 s | 5 | 2,8 min |
| 6TiSCH, 4 *cells* | 237 a 271 s | 0 | 2,9 h | 585 s | 14 s | 8 | 3,5 min |
| 6TiSCH, 5 *cells* (padrão) | 190 a 216 s | 0 | 2,3 h | 470 s | 12 s | 8 | 3,5 min |
| 6TiSCH, 6 *cells* | 161 a 183 s | 0 | 2,0 h | 392 s | 12 s | 5 | 2,8 min |
| 6TiSCH, 10 *cells* (acima do teto) | 96 a 108 s | 0 | 1,2 h | 237 s | 12 s | 5 | 2,8 min |
| 6TiSCH, 20 *cells* (acima do teto) | 49 a 55 s | 0 | 0,6 h | 123 s | 11 s | 8 | 3,5 min |
| Wi-SUN FAN, 50 kbps | 5,3 a 5,9 s | 0 | 4 min | 12,5 s | 1,1 s | 3 | 2,2 min |
| Wi-SUN FAN, 150 kbps (`MARKET_ROUND_TIMEOUT=5`) | 1,8 a 2,1 s | 0 | 1,3 min | 4,8 s | 0,5 s | 395 | 27 min |
| Wi-SUN FAN, 300 kbps | não fecha | | | | | | |

- Na 6TiSCH o tempo cai na proporção do número de *cells*, como o cálculo
  prevê, e o ciclo 3 fica dentro do orçamento a partir de 4 *cells* por enlace.
- Acima de 7 *cells* o concentrador, com 7 vizinhos e tráfego nos dois
  sentidos, precisaria de mais *timeslots* do que os 101 do *slotframe*. O
  modelo não verifica esse limite, e por isso 10 ou 20 *cells* dariam tempos
  menores que nenhuma rede real alcançaria. A conta está em
  [Quantas cells por enlace](explanation/communication-network.md#quantas-cells-por-enlace).
- O Wi-SUN a 50 kbps, com o mesmo rádio da tese, fica duas ordens de grandeza
  abaixo, porque transmite assim que o meio está livre, sem esperar uma *cell*, e
  em quadros de 1.280 bytes.
- A 150 kbps a rede cai para 50 enlaces, e o enlace entre a subestação e a
  barra 632 perde 15% dos quadros de 127 bytes, cerca de 80% dos de 1.280. A
  negociação converge, mas 395 das 3.504 mensagens se perdem (11%), quase todas
  com os prosumidores 632 e 675. O reenvio recupera as demais, menos as duas
  assinaturas do despacho desses prosumidores (a FIPA-Subscribe não tem reenvio)
  e uma proposta da operação, que entra como nula. O resultado elétrico não muda
  porque o circuito recebe a programação acordada pelo mercado, independentemente
  do que chega a cada prosumidor.
- A 300 kbps (38 enlaces) a rede não fecha o laço do mercado. A negociação
  converge, mas três assinaturas do despacho se perdem, só 7 dos 10 prosumidores
  recebem a programação, o despacho termina no tempo limite e, na operação, o
  concentrador esgota as tentativas e programações entram como nulas. Na
  execução de 22/10/2026, com outro sorteio da topologia, também não fechava.
  Uma taxa maior só ajuda enquanto o alcance do rádio ainda cobre o alimentador.
- Os dois modelos não representam a disputa pelo meio entre mensagens. No Wi-SUN
  essa disputa existe (o concentrador tem um rádio só e enviaria os 10 despachos
  em sequência, cerca de 80 s no total), enquanto na 6TiSCH as *cells* são
  reservadas por enlace, e ali o modelo é menos otimista.

## Onde ficam os arquivos

Cada execução grava numa pasta própria de `output/`, que no caso padrão é
`output/Co_simulacao_completa/` ([o nome da pasta](reference/output-files.md#o-nome-da-pasta)). A lista do que cada arquivo contém está em
[Arquivos de saída](reference/output-files.md), e as figuras em `figuras/`,
dentro da mesma pasta.
