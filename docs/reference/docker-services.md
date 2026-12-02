# Serviços Docker

O `docker-compose.yaml` define seis serviços na rede `opentes-net`, cada um
construído pelo Dockerfile do time responsável. Não os suba manualmente, porque o
`run.sh` os sobe na ordem necessária e espera cada um ficar pronto.

| Serviço | Imagem (Dockerfile) | Porta | Comando | Papel |
|---|---|---|---|---|
| `omnet` | `opentes/omnet` (`teams/tscc-com-opentes/omnet-dir/Dockerfile`) | 5556 | gera a rede (`python -m cosim.ieee13`), compila e roda `sim_exec -f consulta.ini` | o OMNeT++, em laço próprio, só com `NET_BACKEND=omnet` |
| `comunicacao` | `opentes/comunicacao` (`teams/tscc-com-opentes/mosaik-dir/Dockerfile`) | 5674 | `python omnet_consulta.py --remote 0.0.0.0:5674` | o simulador Mosaik de comunicação, que consulta o `omnet` por ZeroMQ, só com `NET_BACKEND=omnet` |
| `grid` | `opentes/grid` (`teams/tsre-der-opentes/dockerfile`) | 5671 | `python -m simulators.opendss.api_opendss --remote 0.0.0.0:5671` | o circuito no OpenDSS, resolvido a cada passo de 15 min |
| `collector` | `opentes/grid` (o mesmo) | 5673 | `python -m simulators.collector.collector --remote 0.0.0.0:5673` | grava tensões e potências de cada passo em `result_<tag>.csv` |
| `pade` | `opentes/pade` (`teams/tteso-agents-opentes/Dockerfile`) | 5678 | `python3 agents/market_agents.py` | os agentes do mercado e o simulador Mosaik deles |
| `mosaik` | `opentes/mosaik` (`teams/mosaik-opentes/Dockerfile`) | nenhuma | `python scenarios/market.py` | o orquestrador, com todos os simuladores, menos o OMNeT++, num só laço |

Os simuladores `--remote` (`grid`, `collector`, `comunicacao`) aceitam uma única
conexão e encerram, por isso o `run.sh` sobe contêineres novos a cada passada. O
`pade` serve uma conexão do Mosaik por execução.

## Volumes

| Serviço | Pasta do host | No contêiner |
|---|---|---|
| `omnet` | `teams/tscc-com-opentes` | `/root/models` |
| `omnet` | `teams/tsre-der-opentes/data` | `/grid-data` (posições dos agentes, somente leitura) |
| `omnet` | `output` | `/output` (levantamento dos enlaces simulados, `tscc_links.csv`) |
| `comunicacao` | `teams/tscc-com-opentes/mosaik-dir` | `/app` (somente leitura) |
| `grid`, `collector` | `teams/tsre-der-opentes/src` | `/app/src` (adaptador, coletor e ferramentas do caso, somente leitura) |
| `grid` | `teams/tsre-der-opentes/data` | `/app/data` (o caso IEEE 13) |
| `mosaik` | `teams/mosaik-opentes` | `/app` |
| `collector`, `mosaik`, `pade` | `output` | `/app/output` |
| `pade` | `teams/tteso-agents-opentes/agentes` | `/app/agents` (somente leitura) |
| `pade` | `teams/tteso-market-opentes` | `/market` (somente leitura) |
| `pade` | `teams/tsre-der-opentes/data` | `/grid-data` (somente leitura) |
| `pade` | `$CPLEX_HOME` | `/opt/cplex` (somente leitura) |

Como o código é montado por volume, mudanças em `teams/` valem na próxima
execução, sem reconstruir a imagem. Mudanças em Dockerfile ou dependências pedem
`docker compose build`.

## Imagens

| Imagem | Base | O que tem |
|---|---|---|
| `opentes/omnet` | `omnetpp/omnetpp:u22.04-6.0` | ZeroMQ (`cppzmq`) e JSON para o servidor de consulta |
| `opentes/comunicacao` | `python:3.12.11-slim` | `mosaik-api-v3` e `pyzmq` |
| `opentes/grid` | `python:3.12.11-slim` | OpenDSS via `py-dss-interface`, o adaptador Mosaik do circuito e o coletor |
| `opentes/pade` | `python:3.12.11-slim` | PADE 3.0, Pyomo, `mosaik-api-v3`, pyzmq e `py-dss-interface` (o CPLEX vem do host) |
| `opentes/mosaik` | `python:3.12.11-slim` | Mosaik 3.5, pandas e matplotlib, para o orquestrador e as figuras |
