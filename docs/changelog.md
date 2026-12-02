# Changelog

As mudanças entram no `main` por pull request. A lista abaixo resume cada um,
do mais recente ao mais antigo.

## A rede de comunicação no laço do Mosaik

- O simulador de comunicação passa a ser um simulador do Mosaik, o `Comunicacao`
  (`teams/tscc-com-opentes/mosaik-dir/omnet_consulta.py`, contêiner
  `comunicacao`), no mesmo laço dos agentes, do OpenDSS e do coletor. O OMNeT++
  (contêiner `omnet`) roda em processo e laço próprios e se comunica apenas com
  ele, por ZeroMQ. Antes, os agentes consultavam o OMNeT++ diretamente, por fora
  do Mosaik.
- Cada agente que usa o meio é uma entidade `AgenteRede` do simulador dos
  agentes, ligada a um `No` do simulador de comunicação. As mensagens saem em
  `msg_out`, e os relatórios de entrega voltam em `msg_in`. Como a negociação
  acontece dentro de um passo de 15 min, os dois simuladores ficam num
  `world.group()` com a volta `weak`, o simulador dos agentes passa a ser
  `hybrid` e o laço se repete no mesmo instante.
- O resultado não muda, com 42 rodadas, os 95 intervalos de operação com 33
  corrigidos, o mesmo resultado elétrico e o ciclo 3 entre 472 e 541 s de rede,
  com a 6TiSCH da tese e com o Wi-SUN FAN. O atraso deixa de ser esperado em
  relógio real, e a passada negociada cai de 24 para menos de 3 min.
- `teams/` passa a ter os cinco componentes, os quatro submódulos e o cenário
  `teams/mosaik-opentes` (antes em `temp/`). Cada contêiner é construído pelo
  Dockerfile do time, e por isso o dos agentes vai para o `tteso-agents-opentes`
  e o do simulador de comunicação para o `mosaik-dir` do TSCC. A pasta `temp/`
  deixa de existir, e com ela o servidor 6TiSCH de referência (`COMM=tese`).
- As branches de integração dos times passam a guardar só o que a co-simulação
  usa, e o restante continua no `main` de cada um. O `market_opentes` lê o caso
  IEEE 13 do TSRE, a única cópia.
- A rede do TSCC fica com sete canais, todos montados sobre o caso: 6TiSCH com
  TSCH e Wi-SUN FAN, do modelo da tese, e RF Mesh, PLC, 4G, 5G e cabo, de taxa
  fixa. Saem o `Link_6TiSCH` e o `Link_WiSUN` de taxa fixa, que tinham o nome das
  tecnologias da tese sem o MAC do rádio, os canais das topologias genéricas
  do TSCC e o `TISCH_MAC`, que repetia o `TSCC_CANAL=Link_WiSUN_FAN`.

## Código dos times por submódulo git

- A rede do TSCC entra pelo submódulo `teams/tscc-com-opentes` (serviço
  `comm-tscc`, `NET_BACKEND=omnet COMM=tscc`), com o modo de consulta por
  mensagem e os canais da tese (`Link_6TiSCH_TSCH`, `Link_WiSUN_FAN`), publicados
  pelo TSCC na `integration-tscc`. Os canais do TSCC continuam
  disponíveis (`TSCC_CANAL`), e a topologia e a subestação são opções
  (`TSCC_TOPOLOGIA`, `TSCC_SUBESTACAO`). Com os canais da tese e a mesma
  topologia de rádio, as 2.978 mensagens de um dia de mercado têm o mesmo
  atraso e a mesma perda que no `comm-opentes`, e o mercado converge nas mesmas 42
  rodadas com o mesmo resultado elétrico.
- O console ganha a rede do TSCC no menu de rede, com canal, topologia e
  subestação.
- `market_opentes`: o solver refaz com ênfase numérica quando o CPLEX não chega
  ao ótimo (base singular no DSO com 3 cenários por prosumidor).
- O código de cada time entra por submódulo em `teams/`, que segue a branch
  `integration-<time>` do repositório do time (`.gitmodules`): `tsre-der-opentes`,
  `tteso-market-opentes`, `tteso-agents-opentes` e `tscc-com-opentes`. Enquanto
  a branch não existe, o submódulo fica no commit do `main` do time.
- Saem as cópias: `simulators/market-opentes/`, `simulators/pade-opentes/pade/`
  e `agents/`, e `simulators/grid-opentes/src/simulators/opendss/` com o
  `opendss_simulator.py`. A pasta `simulators/` deixa de existir: `teams/` faz o
  papel dela, e `grid-opentes/`, `pade-opentes/`, `mosaik-opentes/` e
  `comm-opentes/` (as imagens e o código de ligação da integração) vão para `temp/`, pasta
  provisória que se esvazia à medida que cada time absorve a sua parte
  (`temp/README.md`). O contêiner `grid` roda o adaptador do TSRE direto
  (`python -m simulators.opendss.api_opendss`), e a imagem `pade` instala o
  `pade-agents==3.0` do PyPI.
- A rede elétrica passa para `teams/tsre-der-opentes`, na branch
  `integration-tsre`, reduzida ao que o caso usa: o adaptador do OpenDSS, o
  coletor do TSRE, o caso IEEE 13 e as ferramentas que o geram. Os contêineres
  `grid` e `collector` deixam de usar `temp/grid-opentes` e o coletor antigo.
- O coletor do TSRE grava `NaN` na fase que a barra não tem, no lugar de `0.0`,
  porque a ARGOS do TSDQ lê `0.0` como tensão crítica.
- Novo comando `opentes submodulos [atualizar]`, e o `run.sh` passa a esperar o
  `grid` ficar pronto, pelo log, antes de subir o Mosaik.
- Página nova: [Organização dos repositórios](explanation/repositories.md).
- Resultados conferidos contra o `main` e contra a referência de 21/10/2026:
  por fase e por barra, mesmas rodadas (42 e 48) e potências, tensões com
  diferença máxima de 2e-9 pu; `neutro` idêntico; saídas do `centralizado`
  idênticas.

## Adaptador do OpenDSS atualizado para o do TSRE

- O adaptador do OpenDSS (`simulators/grid-opentes/src/simulators/opendss/`)
  passa a ser a cópia sem alteração do `tsre-der-opentes` no commit `b086ea8`
  (10/11/2026), no lugar da cópia de maio de 2026 (`api_opendss.py` e
  `opendss_wrapper.py`).
- Resultados conferidos contra a versão anterior nos modos por fase, por barra
  e `MARKET_REGULADOR=neutro`: mesmas rodadas e potências, e tensões com
  diferença máxima de 8e-9 pu.
- O coletor mantém `0.0` na fase que a barra não tem, e o modo `neutro` passa a
  enviar a derivação 0 de forma explícita.

## Documentação no padrão do OpenTES

- Site reorganizado no modelo do `tsre-der-opentes`: `mkdocs.yml` na raiz,
  seções de primeiros passos, tutoriais, guias, referência, conceitos e
  contribuição, e API gerada das docstrings.
- Publicação automática no GitHub Pages pelo workflow de CI.

## #10, 04/11/2026: mercado por fase

- Análise por fase no mercado da IEEE 13 (`MARKET_FASE=1`, o novo padrão), com
  inversor de quatro ou de três fios (`MARKET_DISPOSITIVO`).
- O regulador segue as derivações da previsão no cenário de mercado.
- Critério de parada relativo à potência de cada dispositivo, e partida dos
  agentes sem corrida.
- Console interativo no `./run.sh` e o comando `opentes`.
- Diagnóstico da 6TiSCH e retransmissão na verificação de operação.
- Wi-SUN FAN como alternativa à 6TiSCH (`TISCH_MAC=wisun`) e número de *cells*
  por enlace configurável (`TISCH_CELLS`).
- Limpeza do repositório: só o mercado sobre a IEEE 13.

## #9, 01/10/2026: site de documentação

- A documentação reunida num site MkDocs, com os números desatualizados
  corrigidos.

## #8, 21/09/2026: IEEE 13 corrigida

- Temperatura dos PV, medidor do Volt/Var e redimensionamento do armazenamento.

## #7, 17/09/2026: mercado transativo

- O mercado transativo da tese de referência levado à plataforma: modelos de
  otimização, decomposição dual, agentes, liquidação e figuras no formato da
  tese.

## #5, 06/08/2026: execução unificada

- Execução unificada no `run.sh`, com o que não é da IEEE 13 removido.
- Os dois caminhos de instalação documentados: Docker e uv.

## #4, 26/06/2026: experimento de perda

- Varredura de perda de pacotes de 0 a 100% no controle Volt/Var, com várias
  sementes por nível.
- Correções no simulador da rede: congelamento do fluxo no controle dos PV e
  deslocamento das curvas de carga.

## #2 e #3, 12/06/2026: quatro contêineres

- A arquitetura dividida em contêineres por domínio, com o acoplamento causal
  OpenDSS, OMNeT++ e PADE fechado e o controle Volt/Var nos inversores PV.

## #1, 21/05/2026: integração inicial

- Primeira organização dos simuladores das equipes do OpenTES num repositório.
