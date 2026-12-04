# Organização dos repositórios

O `co-simulation-opentes` é o repositório que integra o trabalho dos times do
OpenTES. A pasta `teams/` guarda os cinco componentes da co-simulação, no papel da
antiga `simulators/` do `main`. Quatro deles são submódulos git, cada um ligado à
branch `integration-<time>` do repositório do time, e o quinto é o cenário Mosaik
do próprio projeto. Fora de `teams/` ficam o `run.sh`, o console, o compose e
esta documentação.

```mermaid
flowchart LR
    subgraph teams["teams/"]
        T1[tsre-der-opentes<br/>integration-tsre]
        T2[tscc-com-opentes<br/>integration-tscc]
        T3[tteso-agents-opentes<br/>integration-tteso]
        T4[tteso-market-opentes<br/>integration-tteso]
        T5[mosaik-opentes<br/>do projeto]
    end
    T1 -- dockerfile --> G[grid e collector]
    T2 -- omnet-dir/Dockerfile --> O[omnet]
    T2 -- mosaik-dir/Dockerfile --> C[comunicacao]
    T3 -- Dockerfile --> P[pade]
    T4 -- "market_opentes em /market" --> P
    T5 -- Dockerfile --> M[mosaik]
    M --- G
    M --- C
    M --- P
    C -- ZeroMQ --- O
    G --> R[(output/<br/>CSV e JSON)] --> D[TSDQ<br/>ARGOS]
```

Cada contêiner é construído pelo Dockerfile do próprio time e monta o código
dele por volume, de modo que uma alteração no código de um time vale na
próxima execução, sem reconstruir a imagem. O que entra no laço do Mosaik está em
[A plataforma](architecture.md).

## Os componentes

| Pasta | Repositório | Branch | O que a co-simulação usa | Contêiner |
|---|---|---|---|---|
| `teams/tsre-der-opentes` | [grei-ufc/tsre-der-opentes](https://github.com/grei-ufc/tsre-der-opentes) | `integration-tsre` | o adaptador do OpenDSS, o coletor, o caso IEEE 13 de mercado (`data/13Bus/`) e as ferramentas que o geram | `grid`, `collector` (o caso também em `omnet` e `pade`, em `/grid-data`) |
| `teams/tscc-com-opentes` | [grei-ufc/tscc-com-opentes](https://github.com/grei-ufc/tscc-com-opentes) | `integration-tscc` | o simulador Mosaik de comunicação (`mosaik-dir/omnet_consulta.py`) e o OMNeT++ no modo de consulta (`omnet-dir/`), com a topologia IEEE 13 de `cosim/` | `comunicacao`, `omnet` |
| `teams/tteso-agents-opentes` | [grei-ufc/tteso-agents-opentes](https://github.com/grei-ufc/tteso-agents-opentes) | `integration-tteso` | os agentes do mercado e o simulador Mosaik deles (`agentes/market_agents.py`), e a camada de rede (`agentes/network_link.py`) | `pade` |
| `teams/tteso-market-opentes` | [grei-ufc/tteso-market-opentes](https://github.com/grei-ufc/tteso-market-opentes) | `integration-tteso` | a biblioteca `market_opentes`, com os modelos de otimização, a decomposição dual, a operação, a liquidação e as figuras | `pade` e `mosaik` (figuras), em `/market` |
| `teams/mosaik-opentes` | este repositório | | o cenário `scenarios/market.py`, que liga todos os simuladores num laço | `mosaik` |

A branch `integration-<time>` de cada time guarda só o que a co-simulação usa e o
Dockerfile do contêiner dele. O restante do repositório (outros cenários,
interfaces, exemplos, testes, documentação própria) continua no `main` do time.
O commit em uso é sempre o que o `co-simulation-opentes` registra, e nenhum
submódulo se atualiza sozinho.

O PADE e o TSDQ ficam fora de `teams/`. O PADE é instalado na imagem
`opentes/pade` como o pacote publicado `pade-agents==3.0`
([grei-ufc/pade](https://github.com/grei-ufc/pade)). O TSDQ não participa da
co-simulação, porque a ARGOS
([tsdq-dataview-opentes](https://github.com/grei-ufc/tsdq-dataview-opentes)) lê
os resultados depois. Por isso os arquivos de `output/` seguem o formato que ela
aceita, em CSV com a primeira coluna de tempo e as colunas nomeadas
`<simulador>.<entidade>-<atributo>` (por exemplo `DSS-0.Bus-611-V3_pu`), com
`NaN` na fase que a barra não tem, porque `0.0` é medição válida para a ARGOS.
A topologia JSON vinculada ao CSV pelo hash SHA-256 (campo `results_sha256`)
está descrita em
[docs/entrada_topologia.md](https://github.com/grei-ufc/tsdq-dataview-opentes/blob/main/docs/entrada_topologia.md)
do TSDQ, e o `run.sh` a grava em `eletrico/` ao fim de cada comando
([Arquivos de saída](../reference/output-files.md#a-pasta-de-uma-execucao)).

## O que é do `co-simulation-opentes`

| Pasta | O que tem |
|---|---|
| `run.sh`, `cli/` | o comando `opentes` e o console |
| `docker-compose.yaml` | os seis serviços, construídos pelos Dockerfiles de `teams/` |
| `.gitmodules`, `teams/` | os submódulos dos times e o cenário Mosaik |
| `pyproject.toml`, `uv.lock` | o ambiente Python local, para a IDE e a documentação |
| `docs/`, `mkdocs.yml` | esta documentação |

## Regras de trabalho

1. As mudanças de cada time ficam em `teams/`, na branch `integration-<time>`
   do submódulo, que guarda só o que o caso do OpenTES usa.
2. Cada time mantém o Dockerfile do próprio contêiner na branch de integração, e
   o compose do projeto só os constrói e monta o código.
3. Toda atualização de submódulo é conferida contra os resultados de
   referência antes de ser registrada (ver
   [Conferir uma mudança](../contributing/development-setup.md#conferir-uma-mudanca)).

## Clonar e atualizar

```bash
git clone --recurse-submodules https://github.com/grei-ufc/co-simulation-opentes
# num clone que já existe, sem os submódulos:
git submodule update --init
```

O `opentes submodulos` mostra, para cada submódulo, a branch que ele segue, se
ela já existe no repositório do time e qual commit está em uso:

```bash
opentes submodulos             # o estado
opentes submodulos atualizar   # cada um vai para a ponta da sua integration-<time>
opentes market                 # confere o resultado
git add teams/ && git commit   # registra os commits novos
```

O `run.sh` recusa rodar se algum submódulo estiver vazio, com a instrução para
baixá-lo.
