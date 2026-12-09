# Redes de comunicação

Este tutorial executa a mesma negociação com as mensagens passando por redes
diferentes e mostra onde ver o efeito de cada uma. O resultado elétrico é o
mesmo em todas, e muda apenas o tempo que a negociação gasta na rede.

A rede do projeto é a do TSCC (`teams/tscc-com-opentes`). Cada mensagem de um
agente sai do simulador dos agentes pelo Mosaik e chega ao simulador de
comunicação, que consulta o OMNeT++, por ZeroMQ, sobre o caminho, o atraso e a
perda. O OMNeT++ roda em laço próprio, no contêiner `omnet`, e leva um pacote
pelos nós, filas e canais da topologia IEEE 13. O modelo de cada canal está em
[A rede de comunicação](../explanation/communication-network.md).

## 1. 6TiSCH com TSCH, o padrão

```bash
./run.sh market
```

É a rede da tese (Melo, 2022) no OMNeT++ do TSCC, com o canal
`Link_6TiSCH_TSCH`, malha pelo modelo de rádio da tese e subestação pelo rádio.
O `run.sh` sobe o `omnet`, que monta a topologia e compila a simulação (na
primeira vez, alguns minutos), espera a mensagem `pronto` e só então sobe o
simulador de comunicação e os demais. A co-simulação leva cerca de 3 minutos.

O atraso de cada mensagem é tempo simulado pelo OMNeT++. Ele entra na
contabilidade dos ciclos e no traço de mensagens, sem espera em relógio real, e
por isso as 5,8 h de rede que a negociação gasta correspondem a poucos minutos
de execução.

## 2. Wi-SUN FAN, o mesmo rádio com acesso por disputa

```bash
TSCC_CANAL=Link_WiSUN_FAN ./run.sh market    # output/Co_simulacao_completa_wisun50k/
```

Leva cerca de 2,5 minutos.

## 3. Canais de taxa fixa e outras topologias

```bash
# RF Mesh em estrela, com a subestação por cabo
TSCC_CANAL=RFMesh TSCC_TOPOLOGIA=estrela TSCC_SUBESTACAO=cabo \
  MARKET_ROUND_TIMEOUT=6 ./run.sh market    # output/Co_simulacao_completa_rfmesh_estrela_sub_cabo/
```

`TSCC_CANAL` aceita os sete canais do `Profiles.ned` do TSCC, `Link_6TiSCH_TSCH`,
`Link_WiSUN_FAN`, `RFMesh`, `PLC`, `Link_4G`, `Link_5G` e `Link_Wired`, e vários
separados por vírgula se alternam entre os enlaces. `TSCC_TOPOLOGIA` escolhe
entre a malha da tese e a estrela, e `TSCC_SUBESTACAO` entre o rádio e o cabo
para o concentrador, o DSO e o mercado. Nos canais de taxa fixa, cada mensagem
perdida faz o remetente aguardar o tempo limite da rodada em relógio real (15 s,
por padrão) antes de retransmitir. Essa espera domina a execução, e
`MARKET_ROUND_TIMEOUT=6` a encurta sem alterar o resultado. O levantamento dos
enlaces simulados fica em `output/<pasta>/comunicacao/tscc_links.csv`.

## 4. Entrega ideal e canal com perda

```bash
NET_BACKEND=ideal ./run.sh market                              # output/Simulacao_ideal/
NET_BACKEND=lossy NET_DROP_PROBABILITY=0.05 ./run.sh market    # output/Simulacao_com_perda_5pct/
```

Nos dois casos as mensagens ficam dentro do processo dos agentes, e o `omnet` e
o simulador de comunicação não são iniciados. A entrega ideal leva cerca de um
minuto e serve de controle. No canal com perda, cada mensagem se perde com a
probabilidade dada, e os agentes retransmitem quando o tempo limite da rodada se
esgota (3 s com `NET_TIME_SCALE=0.02`). Com 5% de perda, a negociação converge
nas mesmas 42 rodadas, com 18 retransmissões, e o resultado elétrico é idêntico
ao da entrega ideal.

## Onde olhar

Em cada pasta, o `run.json` registra o tempo de rede de cada ciclo e as
retransmissões, e o `msg_trace.csv` tem uma linha por mensagem (remetente,
destino, tamanho, atraso, perda). As figuras de comunicação são geradas pelo
`./run.sh figuras` com as mesmas variáveis da execução, ou com a pasta em
`OPENTES_SAIDA`.

```bash
TSCC_CANAL=Link_WiSUN_FAN ./run.sh figuras
```

| Figura | O que mostra |
|---|---|
| `mensagens.png` | tamanho e tempo de recepção de cada mensagem ao longo da co-simulação |
| `mensagens_distribuicao.png` | histograma e distribuição acumulada das mesmas duas grandezas |
| `per_distancia.png` | PER contra a distância entre agentes, do `tscc_links.csv` da execução |

## O que esperar

A tabela abaixo foi medida com o mercado padrão (a linha da 6TiSCH em
07/12/2026, as outras em 02/12/2026), e em todas as linhas a negociação
convergiu em 42 rodadas, com o mesmo resultado elétrico.

| Rede | Ciclo 3 por rodada | Mensagens perdidas e recuperadas | Co-simulação |
|---|---|---|---|
| 6TiSCH com TSCH, 5 *cells*, malha, rádio (padrão) | 190 a 216 s | 8 de 2.991 | 3,5 min |
| Wi-SUN FAN, 50 kbps | 5,3 a 5,9 s | 3 de 2.983 | 2,5 min |
| RF Mesh, estrela, cabo (`MARKET_ROUND_TIMEOUT=6`) | 2,5 ms | 458 de 3.617 (13%) | 22 min |
| Entrega ideal | 0 | 0 | 1 min |

O orçamento de rede de cada ciclo é de 300 s. No 6TiSCH com TSCH o ciclo 3 passa
dele em todas as 42 rodadas com 1, 2 ou 3 *cells*, e fica dentro a partir de 4.
O padrão, 5, deixa 28% de folga, e acima de 7 o nó da subestação já não cabe no
*slotframe*. A tabela completa, com 1 a 6, 10 e 20 *cells* e o Wi-SUN nas três taxas, está em
[Resultados](../results.md#comparacao-de-redes-numero-de-cells-da-6tisch-e-wi-sun-fan).
Para escolher a rede de um estudo, veja
[Escolher a rede de comunicação](../how-to-guides/choose-network.md).
