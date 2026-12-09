# A rede de comunicação

A rede entre os agentes é a do TSCC (`teams/tscc-com-opentes`), simulada no
OMNeT++ com a topologia IEEE 13 e sete canais, e entra na co-simulação com
`NET_BACKEND=omnet`, o padrão. Dois dos canais seguem o modelo da tese, com o
rádio IEEE 802.15.4g, perda de quadro pelo modelo de propagação de Pister-Hack e
roteamento multi-salto (Melo, 2022, seção 6.1.5).

## No laço do Mosaik, com o OMNeT++ em laço próprio

A rede é formada por dois processos do TSCC. O simulador de comunicação
(`mosaik-dir/omnet_consulta.py`, contêiner `comunicacao`) é um simulador Mosaik
como os outros e participa do mesmo laço. O OMNeT++ (`omnet-dir/`, contêiner
`omnet`) roda em processo e laço próprios e se comunica apenas com o simulador de
comunicação, por ZeroMQ, na porta 5556.

```mermaid
flowchart LR
    subgraph mosaik["laço do Mosaik"]
        A[PadeMarket<br/>AgenteRede] -- "msg_out: id, de, para, bytes" --> C[Comunicacao<br/>No]
        C -. "msg_in: id, entregue, atraso, saltos" .-> A
    end
    C -- "route: origem, destino, bytes" --> O[OMNeT++<br/>ServidorConsulta]
    O -- "atraso, saltos, perda" --> C
    X[(13Bus/nodes_xy.csv)] --> O --> L[(output/.../tscc_links.csv)]
```

Cada agente que usa o meio é uma entidade `AgenteRede` do simulador dos agentes,
ligada a uma entidade `No` do simulador de comunicação, no nó do agente na
topologia. A mensagem enviada por um agente permanece no processo dos agentes
e vai para `msg_out`. O Mosaik a leva ao simulador de comunicação, que consulta
o OMNeT++ sobre o caminho, o atraso e a perda e devolve um relatório. O relatório chega ao destino quando a mensagem é entregue, e à origem
quando ela se perde. Só depois do relatório a mensagem entregue segue para o
agente de destino.

A negociação acontece inteira dentro de um passo de 15 minutos, com o relógio da
co-simulação parado. Por isso o simulador dos agentes e o de comunicação ficam
num grupo do Mosaik, e a volta é uma conexão `weak`. Assim o laço se repete no
mesmo instante, com uma leva de mensagens por iteração. O OpenDSS e o coletor só veem o
resultado final de cada instante.

O atraso de cada mensagem é o tempo simulado pelo OMNeT++. Ele vai para a
contabilidade dos três ciclos da janela de 15 min (`run.json`) e para o traço
(`msg_trace.csv`), sem espera em relógio real, de modo que uma negociação com
5,8 h de rede é executada em cerca de 3 min.

## A topologia

As posições dos agentes vêm do caso (`nodes_xy.csv`, gerado com o comprimento
real de cada linha). Antes de compilar, o contêiner `omnet` monta a rede com
`python -m cosim.ieee13`:

| Variável | Padrão | O que escolhe |
|---|---|---|
| `TSCC_TOPOLOGIA` | `malha` | com `malha`, os enlaces são os pares com PER abaixo de 0,5 no modelo de rádio da tese, com rotas de vários saltos; com `estrela`, cada barra se comunica direto com o concentrador |
| `TSCC_SUBESTACAO` | `radio` | com `radio`, concentrador, DSO e mercado também se comunicam pelo rádio, como na tese; com `cabo`, os três ficam ligados por cabo na subestação |
| `TSCC_ENLACES` | vazio | um `tisch_links.csv` a repetir; vazio, o levantamento de rádio é sorteado com `TSCC_SEMENTE` |

O levantamento dos enlaces simulados vai para `output/<pasta>/comunicacao/tscc_links.csv`,
e o `./run.sh figuras` o usa na figura do PER por distância.

## Os canais

| `TSCC_CANAL` | Canal | Modelo |
|---|---|---|
| `Link_6TiSCH_TSCH` (padrão) | 6TiSCH com TSCH | rede da tese, em que cada enlace transmite um quadro de 127 bytes em cada *cell* reservada do *slotframe* de 4,04 s (`TISCH_CELLS`, padrão 5, dimensionado pelo orçamento de 300 s do ciclo) |
| `Link_WiSUN_FAN` | Wi-SUN FAN | mesmo rádio e mesma propagação, com acesso por CSMA/CA, salto de canal assíncrono e quadros de 1.280 bytes (`TISCH_RATE_BPS` de 50, 150 ou 300 kbps) |
| `RFMesh` | RF Mesh | 150 kbps, 20 ms e PER de 3% |
| `PLC` | PLC de banda estreita | 100 kbps, 30 ms e PER de 2% |
| `Link_4G` | 4G | 50 Mbps, 35 ms (desvio de 8 ms) e PER de 0,5% |
| `Link_5G` | 5G | 500 Mbps, 5 ms (desvio de 1 ms) e PER de 0,001% |
| `Link_Wired` | cabo | 1 Gbps, 1 ms e sem perda |

Os cinco últimos são canais de taxa fixa, com a taxa, o atraso e o PER
declarados no `Profiles.ned`. Neles o `AgentNode` acrescenta a perda pela
distância e uma fila de 5 pacotes por porta. Vários canais separados por vírgula
se alternam entre os enlaces.

No Wi-SUN, a sensibilidade piora 10·log₁₀(R / 50 kbps) dB com a taxa, e por
isso taxas maiores resultam em menos enlaces e mais saltos. O erro de quadro cresce com o
tamanho, PER(L) = 1 − (1 − PER₁₂₇)^(L/127).

## De onde vem o tempo da 6TiSCH

Com *c* *cells* por enlace num *slotframe* de 4,04 s, um enlace transmite um
quadro de 127 bytes a cada 4,04/*c* s. Uma mensagem de *N* quadros leva, num
salto, cerca de *N* × 4,04 / *c* segundos, mais a espera do primeiro quadro (até
um *slotframe*) e as retentativas. Com as 5 *cells* do padrão, um enlace escoa
cerca de 157 B/s, e uma mensagem de 24 kB, com 190 quadros, leva 154 s, que é a
mediana medida na negociação.

No IEEE 13, o concentrador fica no transformador da subestação, na mesma
coordenada do DSO e do agente de mercado, e todo o tráfego dos ciclos 2 e 3
acontece entre esses três. Com `TSCC_SUBESTACAO=cabo`, essa troca sai do rádio
([Resultados](../results.md#de-onde-vem-esse-tempo)).

## Quantas cells por enlace

A tese não informa o número de *cells*, e o padrão da plataforma vem de um
dimensionamento com dois limites.

O limite de baixo é o tempo. Cada ciclo tem 300 s da janela de 15 minutos, e a
maior mensagem do ciclo 3, do agente de mercado ao DSO, tem 268 quadros e
atravessa um salto. Para caber, 268 × 4,04 / *c* ≤ 300, ou seja, *c* ≥ 3,6: são
necessárias pelo menos 4 *cells*. A varredura confirma a conta (cenário padrão,
07/12/2026, mesmo resultado elétrico e 42 rodadas em todas as linhas):

| *Cells* | Ciclo 3 por rodada | Rodadas acima de 300 s | Despacho, maior atraso | Ocupação do concentrador |
|---|---|---|---|---|
| 1 | 945 a 1.080 s | 42 | 2.319 s | 14 de 101 *timeslots* |
| 2 | 472 a 541 s | 42 | 1.168 s | 28 |
| 3 | 315 a 361 s | 42 | 781 s | 42 |
| 4 | 237 a 271 s | 0 | 585 s | 56 |
| 5 (padrão) | 190 a 216 s | 0 | 470 s | 70 |
| 6 | 161 a 183 s | 0 | 392 s | 84 |

O limite de cima é o *slotframe*. Ele tem 101 *timeslots*, um deles reservado à
*cell* compartilhada da configuração mínima, e um nó com um único rádio usa no
máximo uma *cell* por *timeslot*. Uma *cell* dedicada serve a um sentido do
enlace, e o mercado troca mensagens nos dois, então um nó com *k* vizinhos na
rota ocupa 2*kc* *timeslots*. Nas rotas do levantamento padrão, o concentrador
fala com 7 vizinhos: com 7 *cells* ele ocupa 98 *timeslots*, e com 8 já não
cabe. O modelo calcula cada enlace em separado e não verifica esse limite, por
isso aceita 10 ou 20 *cells* e devolve tempos que nenhum escalonamento real
produziria.

Entre 4 e 7, o padrão é 5. Com 4, o ciclo 3 fica a menos de 10% do orçamento,
pouca folga para um modelo sem fila nem disputa e para uma mensagem que cresce
com o número de portas do caso. Com 5, a folga é de 28% e o concentrador ainda
deixa 30 *timeslots* livres para o tráfego de controle da 6TiSCH e para outras
aplicações; com 6, a folga sobe para 39%, mas a ocupação chega a 84 de 101. As
*cells* a mais só servem à negociação do dia seguinte: na operação, a maior
mensagem tem 1,4 kB e cabe com folga em qualquer linha da tabela. A MSF faria
esse ajuste de forma dinâmica, acrescentando *cells* durante a rajada da
negociação e retirando-as depois.

## Limitações do modelo

Nos canais da tese não há disputa pelo meio entre mensagens, porque o simulador
de comunicação consulta o OMNeT++ uma mensagem por vez. No Wi-SUN essa disputa
existe, já que o concentrador tem um único rádio e enviaria os 10 despachos em
sequência. Na 6TiSCH as *cells* são reservadas por enlace, e ali o modelo é menos
otimista.

## Os arquivos

```
teams/tscc-com-opentes/
  mosaik-dir/omnet_consulta.py   o simulador Mosaik de comunicação
  omnet-dir/ServidorConsulta.*   o lado OMNeT++ da consulta por mensagem
  omnet-dir/AgentNode.*          o nó: filas, canais, roteamento, perda
  omnet-dir/ExtensaoOpenTES.h    os canais da tese e o roteamento por ETX
  omnet-dir/Profiles.ned         os canais
  omnet-dir/consulta.ini         a configuração da simulação
  cosim/                         a topologia IEEE 13 e o modelo de rádio da tese
```
