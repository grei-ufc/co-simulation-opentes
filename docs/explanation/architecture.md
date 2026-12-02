# A plataforma

A plataforma reúne quatro simuladores, cada um de um time, num só laço do
Mosaik, além do OMNeT++, que roda em laço próprio e é acessado apenas pelo
simulador de comunicação. Nenhum simulador conhece os outros, porque o Mosaik
decide quem executa em cada instante e transporta os dados entre eles.

| Contêiner | Pasta | Simulador Mosaik | Domínio |
|---|---|---|---|
| `pade` | `teams/tteso-agents-opentes` | `PadeMarket` (hybrid) | os agentes do mercado, sobre o PADE |
| `comunicacao` | `teams/tscc-com-opentes/mosaik-dir` | `Comunicacao` (event-based) | a rede de comunicação |
| `omnet` | `teams/tscc-com-opentes/omnet-dir` | nenhum (laço próprio, ZeroMQ) | o OMNeT++ |
| `grid` | `teams/tsre-der-opentes` | `DSS` (time-based) | a rede elétrica, no OpenDSS |
| `collector` | `teams/tsre-der-opentes` | `ElecCollector` (event-based) | grava as tensões e potências de cada passo |
| `mosaik` | `teams/mosaik-opentes` | o orquestrador | o cenário de mercado |

O mercado (`teams/tteso-market-opentes`) é uma biblioteca Python, sem contêiner
próprio, com os modelos de otimização (Pyomo), a decomposição dual, a liquidação
e as figuras. Os agentes a importam, e ela também roda sozinha, sem agentes, no
comando `./run.sh centralizado`.

Cada contêiner é construído pelo Dockerfile do próprio time e monta o código
dele de `teams/`. A divisão entre os repositórios está em
[Organização dos repositórios](repositories.md).

## O laço

```mermaid
flowchart LR
    subgraph mosaik["Mosaik"]
        subgraph grupo["grupo: laço no mesmo instante"]
            P[PadeMarket] -- msg_out --> C[Comunicacao]
            C -. msg_in, weak .-> P
        end
        P -- P_kw, Q_kvar, tap --> D[DSS]
        D -- V1_pu..V3_pu --> K[ElecCollector]
        P -- P_kw --> K
    end
    C <-- ZeroMQ --> O[OMNeT++]
```

Cada agente que usa o meio de comunicação é uma entidade `AgenteRede` do
`PadeMarket`, ligada a uma entidade `No` do `Comunicacao`, no nó dele da
topologia. Uma mensagem sai do agente em `msg_out`, o Mosaik a entrega ao
simulador de comunicação, que consulta o OMNeT++, e o relatório (entregue ou
perdida, atraso, saltos) volta em `msg_in`. Só então a mensagem entregue segue
para o agente de destino. Nenhum agente fala com o OMNeT++ ou com outro agente
por fora do Mosaik.

A negociação do dia seguinte acontece dentro do passo de 15 min em `t = 0`, e a
de cada intervalo da operação dentro do passo dele, com o relógio da
co-simulação parado. Por isso os dois simuladores ficam num `world.group()`, e
a volta é uma conexão `weak`. O Mosaik repete o par `PadeMarket` e
`Comunicacao` no mesmo instante, com uma leva de mensagens por iteração, até a
fase terminar. O OpenDSS e o coletor, fora do grupo, rodam uma
vez por instante, com o resultado final.

O atraso de cada mensagem é o tempo simulado pelo OMNeT++. Ele vai para a
contabilidade dos três ciclos da janela de 15 min, com o orçamento de cada um, e
para o traço de mensagens (`msg_trace.csv`), sem espera em relógio real.

## Uma execução

```mermaid
sequenceDiagram
    participant M as Mosaik
    participant P as PadeMarket
    participant C as Comunicacao
    participant N as OMNeT++
    participant G as DSS
    Note over M,G: t = 0, programação do dia seguinte
    M->>P: step(0)
    loop uma leva de mensagens por iteração
        P->>M: msg_out (passo responde com None)
        M->>C: msg_in
        C->>N: route (uma consulta por mensagem)
        N->>C: atraso, perda, saltos
        C->>M: msg_out (relatórios)
        M->>P: step(0) com msg_in
    end
    P->>M: fase concluída, próximo passo em 900 s
    M->>G: potências e derivações do instante
    loop a cada 15 min (95 vezes)
        M->>P: step(t), operação com o mesmo laço
        M->>G: aplica e resolve o fluxo de potência
    end
```

O `./run.sh market` executa duas passadas sobre a mesma demanda realizada, a
linha de base, em que os prosumidores executam a própria programação sem
mecanismo algum, e a negociada. A diferença entre as duas isola o efeito do
mercado.

## Os simuladores

### `tteso-agents-opentes`: os agentes

O PADE é o framework de sistemas multiagentes do GREI, em Python, com protocolos
FIPA. A imagem do time instala a versão 3.0 do PyPI (`pade-agents`). Os agentes
(`agentes/market_agents.py`) rodam num único processo e formam um único
simulador Mosaik. A camada `agentes/network_link.py` intercepta o envio de cada
mensagem. Com `NET_BACKEND=omnet`, ela guarda a mensagem para o Mosaik, e com
`ideal` ou `lossy` faz a entrega dentro do próprio processo.

### `tscc-com-opentes`: a rede de comunicação

O repositório tem o simulador Mosaik de comunicação
(`mosaik-dir/omnet_consulta.py`) e o OMNeT++ (`omnet-dir/`), com a topologia
IEEE 13 montada por `cosim/`. O OMNeT++ responde a cada consulta levando um
pacote pelos nós, filas e canais da topologia. Os sete canais, entre eles os dois
do modelo da tese (6TiSCH com TSCH e Wi-SUN FAN), estão descritos em
[A rede de comunicação](communication-network.md).

### `tsre-der-opentes`: a rede elétrica

O OpenDSS é chamado pelo `py-dss-interface`, e o adaptador do TSRE
(`simulators.opendss.api_opendss`) expõe o circuito ao Mosaik (cargas, barras,
reguladores), e o coletor (`simulators.collector.collector`) grava o
`result_<tag>.csv`. O `sensitivity.py` mede as matrizes de sensibilidade de
tensão por perturbação, e o `gen_ieee13_market.py` monta o caso de mercado.

### `mosaik-opentes`: o orquestrador

O cenário `scenarios/market.py` cria as entidades e liga cada barra com
prosumidor, cada porta por fase e cada regulador do OpenDSS a uma entidade dos
agentes, cada agente da rede a um nó do simulador de comunicação, e as tensões
de todas as barras ao coletor.

## Outras pastas

| Pasta | O que tem |
|---|---|
| `teams/` | os simuladores dos times, por submódulo git, e o cenário (ver [Organização dos repositórios](repositories.md)) |
| `docs/` | esta documentação, com o `mkdocs.yml` na raiz e o site compilado em `site/` |
| `output/` | os resultados das execuções, fora do git |

## Cuidados de operação

Os problemas mais frequentes e como resolvê-los estão em
[Problemas comuns](../how-to-guides/troubleshoot-common-issues.md).

!!! danger "Não sonde as portas dos simuladores `--remote`"

    O `grid`, o `collector` e o `comunicacao` aceitam uma única conexão
    Mosaik e encerram depois dela. Um teste de prontidão por TCP consome essa
    conexão e encerra o simulador. O `run.sh` detecta a prontidão pelo log e sobe
    contêineres novos a cada passada.

!!! bug "O OpenDSS da imagem não roda com `--user`"

    A engine falha com segfault se o contêiner não for root. O `run.sh` roda
    como root e devolve a posse dos arquivos ao final.
