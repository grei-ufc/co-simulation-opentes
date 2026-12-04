# OpenTES: mercado transativo por fase sobre a IEEE 13 barras

A [documentação do projeto](https://grei-ufc.github.io/co-simulation-opentes/) traz a instalação, os tutoriais, os guias práticos, a referência dos comandos e das variáveis e os conceitos do caso IEEE 13, do modelo de mercado e da rede de comunicação.

Co-simulação de um mercado transativo num alimentador de distribuição
desequilibrado. Prosumidores com baterias negociam a programação do dia seguinte
com o operador da distribuição (DSO), e um preço sombra por fase coordena os
dois lados para que a tensão de cada fase fique entre 0,97 e 1,03 pu. Agentes, rede de
comunicação e rede elétrica rodam cada um no seu simulador, todos num só laço do
Mosaik.

## Como as peças se encaixam

```mermaid
flowchart LR
    subgraph mosaik["laço único do Mosaik (teams/mosaik-opentes)"]
        subgraph grupo["no mesmo instante"]
            A[PadeMarket<br/>agentes PADE<br/>tteso-agents-opentes] -- mensagens --> C[Comunicacao<br/>tscc-com-opentes]
            C -. relatórios .-> A
        end
        A -- potências,<br/>derivações --> O[DSS<br/>OpenDSS<br/>tsre-der-opentes]
        O -- tensões --> R[ElecCollector<br/>tsre-der-opentes]
    end
    C <-- ZeroMQ --> N[OMNeT++<br/>laço próprio]
    A <-- modelos --> L[tteso-market-opentes<br/>Pyomo + CPLEX]
    R --> Out[(output/)]
```

1. O caso. O `tsre-der-opentes` monta o caso de mercado a partir do circuito
   oficial da IEEE 13 e mede, no próprio OpenDSS, quanto a tensão de cada fase
   muda com 1 kW injetado em cada ponto. Essas matrizes de sensibilidade são as
   que o DSO usa para prever o efeito do armazenamento (`./run.sh caso`).
2. A negociação. No primeiro passo do Mosaik, os agentes do
   `tteso-agents-opentes` negociam com os modelos da biblioteca
   `tteso-market-opentes`. Os prosumidores propõem a programação das baterias, o
   DSO verifica as restrições de tensão e o agente de mercado ajusta o preço
   sombra até os dois lados concordarem. Cada mensagem sai do simulador dos agentes pelo
   Mosaik, atravessa o simulador de comunicação do `tscc-com-opentes`, que
   consulta o OMNeT++ por ZeroMQ, e volta pelo Mosaik com o atraso e a perda.
   Como a negociação acontece dentro de um passo de 15 min, esse laço se repete no
   mesmo instante.
3. A operação. Nos 96 passos seguintes, a programação acordada vai ao OpenDSS
   com a demanda realizada (diferente da prevista), e a cada passo os agentes
   verificam e corrigem o desvio, de novo pela rede de comunicação. O coletor
   grava a tensão de cada fase, o que permite verificar no fluxo de potência
   completo o resultado que a negociação obteve com o modelo linear.

## Onde encontrar cada coisa

| Para entender... | Comece por | E leia |
|---|---|---|
| o que é medido e o que deu | [Resultados](https://grei-ufc.github.io/co-simulation-opentes/results/) | `output/Co_simulacao_completa/` depois de rodar |
| como os simuladores são ligados | [Arquitetura](https://grei-ufc.github.io/co-simulation-opentes/explanation/architecture/) | `teams/mosaik-opentes/scenarios/market.py` |
| como a IEEE 13 vira um caso de mercado | [O caso IEEE 13](https://grei-ufc.github.io/co-simulation-opentes/explanation/ieee13-case/) | `teams/tsre-der-opentes/src/simulators/gen_ieee13_market.py` |
| a formulação: os três modelos e o preço sombra | [O modelo de mercado](https://grei-ufc.github.io/co-simulation-opentes/explanation/market-model/) | `teams/tteso-market-opentes/market_opentes/optimization.py`, `dual.py` |
| quem manda mensagem para quem, e em que ordem | [teams/tteso-agents-opentes/README.md](teams/tteso-agents-opentes/README.md) | `teams/tteso-agents-opentes/agentes/market_agents.py` |
| a rede de comunicação | [A rede de comunicação](https://grei-ufc.github.io/co-simulation-opentes/explanation/communication-network/) | `teams/tscc-com-opentes/docs/INTEGRACAO_OPENTES.md` |
| de onde vem o código de cada time | [Organização dos repositórios](https://grei-ufc.github.io/co-simulation-opentes/explanation/repositories/) | `.gitmodules` e `teams/` |
| como rodar e o que cada variável muda | [Variáveis de ambiente](https://grei-ufc.github.io/co-simulation-opentes/reference/environment-variables/) | `run.sh` e `docker-compose.yaml` |

## Rodar

É preciso ter Docker, Docker Compose e o IBM CPLEX (licença acadêmica, montado
do host em tempo de execução). O código dos times vem por submódulo git, então o
clone leva `--recurse-submodules` (num clone que já existe, `git submodule
update --init`).

```bash
git clone --recurse-submodules https://github.com/grei-ufc/co-simulation-opentes
cd co-simulation-opentes
docker compose build
./run.sh
```

Sem argumentos, o `run.sh` abre um console com o logo, o estado do ambiente
(Docker, imagens, CPLEX, caso) e um menu com as opções de executar, refazer o
último comando, mudar a configuração, ver resultados, log e figuras, reconstruir
as imagens e reiniciar o ambiente. A configuração escolhida fica em `.opentes.env`, e cada
uma grava numa pasta própria de `output/`, para uma execução não apagar a outra.

Para chamar de qualquer pasta como `opentes` (`opentes`, `opentes market`...):

```bash
ln -s "$PWD/run.sh" ~/.local/bin/opentes
```

Os mesmos comandos funcionam direto, para scripts:

```bash
export CPLEX_HOME=$HOME/IBM/CPLEX_Studio2211/cplex
./run.sh centralizado     # a negociação sem agentes, mais a liquidação (~1 min)
./run.sh market           # a co-simulação completa, com a rede (~3 min)
./run.sh figuras          # as figuras, em output/Co_simulacao_completa/figuras/
./run.sh submodulos       # o commit de cada time em uso e as branches integration-*
```

`./run.sh --help` lista os comandos e as variáveis. As principais:
`MARKET_FASE=0` analisa por barra, para comparação;
`MARKET_DISPOSITIVO=equilibrado` troca o inversor de quatro fios pelo de três;
`NET_BACKEND=ideal` tira a rede de comunicação, para um teste rápido;
`TSCC_CANAL`, `TSCC_TOPOLOGIA` e `TSCC_SUBESTACAO` trocam o canal, a topologia e
a subestação da rede.

## Estrutura

```
run.sh                  ponto de entrada: market, centralizado, figuras, caso, submodulos
cli/                    o console interativo que o ./run.sh abre, e o logo
docker-compose.yaml     os seis contêineres e todas as variáveis, comentadas
.gitmodules             os submódulos dos times e a branch integration-<time> de cada um
teams/                  os simuladores: um por time, mais o cenário
  tsre-der-opentes/       TSRE: OpenDSS, coletor e o caso IEEE 13 (contêineres grid e collector)
  tscc-com-opentes/       TSCC: OMNeT++ e o simulador Mosaik de comunicação (omnet e comunicacao)
  tteso-agents-opentes/   TTESO: os agentes PADE do mercado (pade)
  tteso-market-opentes/   TTESO: modelo de mercado, decomposição dual, liquidação, figuras
  mosaik-opentes/         o cenário Mosaik que liga todos num laço (mosaik)
docs/, mkdocs.yml       documentação (MkDocs), publicada no GitHub Pages
output/                 resultados das execuções (fora do git)
pyproject.toml          ambiente Python local (uv), para IDE e scripts fora dos contêineres
```

Os quatro primeiros são submódulos git, na branch `integration-<time>` de cada
repositório, com o Dockerfile do time, e o `mosaik-opentes` é do próprio projeto.

## Documentação

O site está em <https://grei-ufc.github.io/co-simulation-opentes/>, publicado a cada push no `main`. As
páginas ficam em [docs/](docs/) e também podem ser vistas localmente:

```bash
uv run --group docs mkdocs serve    # http://127.0.0.1:8000
```

## Origem e autoria

O mecanismo de mercado vem da tese de doutorado de Lucas Silveira Melo (UFC,
2022, cap. 6), que o formulou e o aplicou a uma rede equilibrada, com uma
tensão e um preço por barra. Este trabalho o estende à IEEE 13, desequilibrada,
em que o operador da distribuição monitora a tensão de cada fase e o preço
sombra é calculado por fase.
As referências completas estão em [O modelo de mercado](https://grei-ufc.github.io/co-simulation-opentes/explanation/market-model/).

Time TTESO do projeto OpenTES, [GREI](https://github.com/grei-ufc), Universidade
Federal do Ceará, com as equipes TSCC (comunicação) e TSRE (rede elétrica), cujos
simuladores entram pelos submódulos em `teams/`, sem cópia. O framework PADE é do
GREI ([grei-ufc/pade](https://github.com/grei-ufc/pade)). Licença em [`LICENSE`](LICENSE).
