# mosaik-opentes: o cenário da co-simulação

Este é o orquestrador do OpenTES, o cenário Mosaik que liga os simuladores dos
times num só laço. Por não pertencer a nenhum time, ele fica no próprio
`co-simulation-opentes`, ao lado dos submódulos em `teams/`.

## O laço

```mermaid
flowchart LR
    subgraph G[grupo: laço no mesmo instante]
        P[PadeMarket<br/>agentes, TTESO] -- msg_out --> C[Comunicacao<br/>rede, TSCC]
        C -. msg_in, weak .-> P
    end
    C <-- ZeroMQ --> O[OMNeT++<br/>laço próprio]
    P -- P_kw, Q_kvar, tap --> D[DSS<br/>OpenDSS, TSRE]
    D -- V1..V3 --> K[ElecCollector<br/>TSRE]
    P -- P_kw --> K
```

| Simulador | Time | Contêiner | Tipo |
|---|---|---|---|
| `PadeMarket` | TTESO (`tteso-agents-opentes`) | `pade` | hybrid |
| `Comunicacao` | TSCC (`tscc-com-opentes/mosaik-dir`) | `comunicacao` | event-based |
| `DSS` | TSRE (`tsre-der-opentes`) | `grid` | time-based, 15 min |
| `ElecCollector` | TSRE (`tsre-der-opentes`) | `collector` | event-based |

O OMNeT++ (contêiner `omnet`) não é um simulador do Mosaik. Ele roda em processo
e laço próprios e se comunica apenas com o `Comunicacao`, por ZeroMQ.

## Como as mensagens atravessam o Mosaik

O `PadeMarket` publica uma entidade `Rede` cujos filhos são os agentes que usam
o meio de comunicação, cada um com o nó dele na topologia. Para cada filho, o
cenário cria um `No` no `Comunicacao` e liga os dois nos dois sentidos.

```python
with world.group():
    pade_sim = world.start("PadeMarket", step_size=900)
    com_sim = world.start("Comunicacao")
...
for agente in pade_sim.Rede().children:
    no = com_sim.No(agente=agente.extra_info["agente"], no=agente.extra_info["no"])
    world.connect(agente, no, ("msg_out", "msg_in"))
    world.connect(no, agente, ("msg_out", "msg_in"), weak=True)
```

A negociação do dia seguinte acontece dentro do passo de 15 min em `t = 0`, e a
de cada intervalo da operação dentro do passo dele. O grupo e a conexão `weak`
fazem o laço entre agentes e rede se repetir no mesmo instante, com uma leva de
mensagens por iteração (`MOSAIK_MAX_LOOP_ITERATIONS`, padrão 100.000). O
OpenDSS e o coletor, fora do grupo, só veem o resultado final de cada instante.

Com `NET_BACKEND=ideal` ou `lossy`, o `Comunicacao` não entra e o canal fica
dentro dos agentes.

## O que há aqui

```
scenarios/market.py   o cenário do mercado transativo sobre a IEEE 13
Dockerfile            a imagem do contêiner mosaik (Mosaik 3.5, pandas, matplotlib)
```

O contêiner `mosaik` também serve ao `./run.sh figuras`, com a biblioteca do
mercado montada.

## Rodar

O cenário roda pelo `run.sh` da raiz, com `./run.sh market`. Ele espera os
simuladores remotos (`pade`, `comunicacao`, `grid`, `collector`) já em
execução, e o `run.sh` os sobe na ordem necessária.
