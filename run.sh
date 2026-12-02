#!/usr/bin/env bash
#
# run.sh - ponto de entrada unico do OpenTES: mercado transativo sobre a IEEE 13.
#
#   ./run.sh               console interativo (cli/console.sh)
#   ./run.sh --help        lista os comandos
#   ./run.sh market        co-simulacao completa (o comando do dia a dia)
#
# Os resultados vao para output/market/ (analise por fase, o padrao), para
# output/market_por_no/ (MARKET_FASE=0, analise por barra, para comparacao) ou
# para a pasta de OPENTES_SAIDA.

set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"   # segue o link de ~/.local/bin/opentes

CASO=teams/tsre-der-opentes/data/13Bus
RESULT=""

usage() {
    cat <<'EOF'
OpenTES - mercado transativo sobre a IEEE 13 barras
(agentes PADE + OpenDSS + OMNeT++, orquestrados pelo Mosaik)

Uso: opentes             console interativo, com menu
     opentes <comando>
     (opentes e um link para este run.sh; sem ele, use ./run.sh na pasta do projeto.
      Para criar: ln -s "$PWD/run.sh" ~/.local/bin/opentes)

Comandos:
  market          Co-simulacao completa, em duas passadas sobre a mesma demanda
                  realizada: 'baseline' (programacao dos prosumidores, sem
                  mecanismo) e 'negociado' (negociacao multiagente e fase de
                  operacao). Grava result_baseline.csv, result_negociado.csv,
                  run.json e, com a rede do projeto, msg_trace.csv e
                  tscc_links.csv.
  centralizado    A mesma negociacao, sem agentes nem Mosaik, mais a liquidacao:
                  figuras.npz, dlmp.csv, flexibility.csv, transactions.csv e
                  market_series.csv. Rapido; e o que alimenta as figuras.
  figuras         As figuras de uma execucao, a partir das saidas dos dois
                  comandos acima, em <resultados>/figuras/.
  caso            Regenera o caso IEEE 13 (gen_ieee13_market.py) e as duas
                  matrizes de sensibilidade. So depois de mudar o circuito,
                  as curvas de PV ou a alocacao de armazenamento.
  submodulos      O codigo de cada time em teams/ (git submodule): o commit
                  fixado e se a branch integration-<time> ja existe.
                  'submodulos atualizar' leva cada um a ponta da sua
                  branch integration-<time>; sem a branch, fica no commit fixado.

Variaveis mais usadas (todas em docker-compose.yaml):
  OPENTES_SAIDA         pasta dos resultados dentro de output/
  CPLEX_HOME            instalacao do CPLEX no host (obrigatoria)
  MARKET_FASE           1 (padrao): tensao e preco sombra por fase; 0: por barra
  MARKET_DISPOSITIVO    independente (padrao, quatro fios) ou equilibrado
  MARKET_REGULADOR      previsao (padrao) ou neutro
  MARKET_CRITERIO       relativo (padrao, MARKET_EPS_REL=1e-3) ou absoluto
  MARKET_SCENARIOS      cenarios por prosumidor: 1 (padrao, deterministico) ou 3
  NET_BACKEND           omnet (padrao, a rede do projeto), ideal ou lossy
  NET_DROP_PROBABILITY  com lossy, a probabilidade de perda de cada mensagem
  NET_TIME_SCALE        com lossy, fracao do atraso esperada em relogio (padrao 0.02)
  TSCC_CANAL            canal da rede: Link_6TiSCH_TSCH (padrao), Link_WiSUN_FAN,
                        RFMesh, PLC, Link_4G, Link_5G ou Link_Wired (cabo)
  TSCC_TOPOLOGIA        malha (padrao) ou estrela
  TSCC_SUBESTACAO       radio (padrao) ou cabo, para concentrador, DSO e mercado
  TISCH_CELLS           cells por enlace do Link_6TiSCH_TSCH (padrao 2)
  TISCH_RATE_BPS        taxa do Wi-SUN FAN: 50000 (padrao), 150000 ou 300000
  MARKET_ROUND_TIMEOUT  espera, em relogio, antes de retransmitir uma mensagem
                        perdida (padrao 15 s com omnet; 6 basta nos canais com perda)

Exemplos:
  export CPLEX_HOME=$HOME/IBM/CPLEX_Studio2211/cplex
  opentes centralizado && opentes market && opentes figuras
  MARKET_FASE=0 opentes market
  NET_BACKEND=ideal opentes market          (rapido, sem rede)
  TSCC_CANAL=Link_WiSUN_FAN OPENTES_SAIDA=market_wisun_50k opentes market
  TSCC_CANAL=PLC TSCC_TOPOLOGIA=estrela OPENTES_SAIDA=market_plc opentes market
EOF
}

# Sem argumentos, num terminal interativo, abre o console.
if [ $# -eq 0 ] && [ -t 0 ] && [ -t 1 ]; then
    exec bash cli/console.sh
fi
if [ "${1:-}" = "console" ]; then
    exec bash cli/console.sh
fi

# --- pasta de resultados ----------------------------------------------------
# OPENTES_SAIDA escolhe outra pasta dentro de output/ (o console usa uma pasta
# por configuracao, para uma execucao nao apagar a outra).
if [ -n "${OPENTES_SAIDA:-}" ]; then SAIDA="$OPENTES_SAIDA"
elif [ "${MARKET_FASE:-1}" = "1" ]; then SAIDA=market; else SAIDA=market_por_no; fi
export MOSAIK_OUTPUT_DIR="/app/output/$SAIDA"
# A rede padrao e a do projeto: o OMNeT++ do TSCC, alcancado pelo simulador de
# comunicacao no laco do Mosaik. `ideal` e `lossy` ficam para testes rapidos.
export NET_BACKEND="${NET_BACKEND:-omnet}"
export NET_TIME_SCALE="${NET_TIME_SCALE:-0.02}"
export MARKET_RUN_DIR="/app/output/$SAIDA"
mkdir -p "output/$SAIDA"

# Limpeza completa: containers, rede e orfaos. Os simuladores --remote aceitam
# uma unica conexao e encerram depois dela, entao cada passada precisa deles novos.
_cleanup() {
    docker compose down --remove-orphans >/dev/null 2>&1 || true
    docker ps -aq --filter "name=opentes-" | xargs -r docker rm -f >/dev/null 2>&1 || true
}

_exige_cplex() {
    if [ ! -x "${CPLEX_HOME:-/nao-definido}/bin/x86-64_linux/cplex" ]; then
        echo "!! CPLEX nao encontrado. Defina CPLEX_HOME, por exemplo:" >&2
        echo "     export CPLEX_HOME=\$HOME/IBM/CPLEX_Studio2211/cplex" >&2
        echo "   Detalhes em docs/getting-started/installation.md" >&2
        exit 1
    fi
    export CPLEX_HOME
}

# Gera uma matriz de sensibilidade (dV/dP, dV/dQ e as derivacoes do regulador no
# ponto da previsao). $1 = arquivo, $2 = opcao extra do sensitivity.py
_sensibilidade() {
    echo ">> gerando $1"
    docker compose run --rm --no-deps -e GRID_DIR=/app/data/13Bus grid \
        python src/simulators/sensitivity.py day $2 \
        --load-csv /app/data/13Bus/load_kw.csv \
        --pv-csv /app/data/13Bus/pv_kw.csv \
        --out "/app/data/13Bus/$1"
}

# A matriz e do circuito, e nao do mecanismo: gera uma vez, e de novo se faltar
# a informacao do regulador (matriz de uma versao anterior).
_garante_sensibilidade() {
    local arq=sensitivity_day.npz opt=""
    if [ "${MARKET_FASE:-1}" = "1" ]; then arq=sensitivity_fase.npz; opt=--por-fase; fi
    if [ ! -f "$CASO/$arq" ] || ! python3 -c "import zipfile,sys; sys.exit('taps.npy' not in zipfile.ZipFile('$CASO/$arq').namelist())" 2>/dev/null; then
        _sensibilidade "$arq" "$opt"
    fi
}

_wait_log() {   # $1 = servico, $2 = padrao do log, $3 = descricao, $4 = segundos
    local i
    echo ">> aguardando $3..."
    for i in $(seq 1 "$4"); do
        if docker compose logs "$1" 2>/dev/null | grep -q "$2"; then return 0; fi
        sleep 1
    done
    echo "!! timeout aguardando $3" >&2
    return 1
}

# Uma passada da co-simulacao. $1 = tag do resultado, $2 = MARKET_NEGOTIATE
_passada() {
    local tag="$1" negocia="$2" sims="grid collector pade"
    _cleanup
    # As MESMAS variaveis nas duas chamadas do compose: se mudassem, o compose
    # recriaria o pade bem na hora em que o mosaik conecta.
    export RESULT_TAG="$tag" MARKET_NEGOTIATE="$negocia"
    if [ "$NET_BACKEND" = "omnet" ]; then
        export NET_TRACE="/app/output/$SAIDA/msg_trace.csv"
        export TSCC_LINKS_CSV="/output/$SAIDA/tscc_links.csv"
        # O OMNeT++ primeiro: o simulador de comunicacao o consulta assim que o
        # Mosaik monta o cenario. A primeira vez compila e leva minutos.
        docker compose up -d omnet
        _wait_log omnet "] pronto" "o OMNeT++ (rede de comunicacao)" 900
        sims="$sims comunicacao"
    fi
    # shellcheck disable=SC2086
    docker compose up -d $sims
    # Pela linha de log, e nao por TCP: o pade so fica pronto depois do listenTCP
    # de todos os agentes, e os simuladores --remote encerram se forem sondados.
    _wait_log pade "market-mas. pronto" "os agentes PADE" 120
    _wait_log collector "awaits connection" "o coletor" 60
    _wait_log grid "awaits connection" "o simulador OpenDSS" 60
    if [ "$NET_BACKEND" = "omnet" ]; then
        _wait_log comunicacao "awaits connection" "o simulador de comunicacao" 120
    fi
    docker compose up --abort-on-container-exit --exit-code-from mosaik mosaik
}

cmd_market() {
    _exige_cplex
    _garante_sensibilidade
    echo ">> passada 'baseline' (programacao dos prosumidores, sem mecanismo)"
    MARKET_OPERATION=0 _passada baseline 0
    echo ">> passada 'negociado' (negociacao multiagente e fase de operacao)"
    _passada negociado 1
    RESULT="output/$SAIDA/"
}

cmd_centralizado() {
    _exige_cplex
    _garante_sensibilidade
    docker compose run --rm --no-deps -w /tmp -e PYTHONPATH=/market pade \
        sh -c "python -m market_opentes.dual --config /grid-data/13Bus/config.json \
               --max-rounds 300 --scenarios ${MARKET_SCENARIOS:-1} \
               --settle-dir /app/output/$SAIDA \
               --out /app/output/$SAIDA/history.json"
    RESULT="output/$SAIDA/"
}

cmd_figuras() {
    # A figura de PER usa o levantamento da rede que a execucao
    # simulou, quando existe; senao, o tisch_links.csv do caso.
    local enlaces=()
    [ -f "output/$SAIDA/tscc_links.csv" ] && enlaces=(--links "/app/output/$SAIDA/tscc_links.csv")
    # O caso fica fora de /app, que e a pasta do cenario montada do host.
    docker compose run --rm --no-deps -v "$PWD/teams/tteso-market-opentes:/market:ro" \
        -v "$PWD/$CASO:/caso:ro" \
        -e PYTHONPATH=/market -e MARKET_GRID_DIR=/caso \
        -e MARKET_DATA_DIR=/caso -e MPLCONFIGDIR=/tmp \
        mosaik python -m market_opentes.figuras --resultados "/app/output/$SAIDA" "${enlaces[@]}"
    RESULT="output/$SAIDA/figuras/"
}

cmd_caso() {
    docker compose run --rm --no-deps -w /app grid python src/simulators/gen_ieee13_market.py
    _sensibilidade sensitivity_day.npz ""
    _sensibilidade sensitivity_fase.npz --por-fase
    RESULT="$CASO/"
}

# --- submodulos (teams/) -----------------------------------------------------
# Cada time entra por um submodulo que segue a branch integration-<time>
# (campo `branch` do .gitmodules). Enquanto a branch nao existe no repositorio
# do time, o submodulo fica no commit fixado aqui, que e o do `main` dele.
_submodulos() {
    git config -f .gitmodules --get-regexp '^submodule\..*\.path$' | awk '{print $2}'
}

_exige_submodulos() {
    local p faltando=""
    for p in $(_submodulos); do
        [ -n "$(ls -A "$p" 2>/dev/null)" ] || faltando="$faltando $p"
    done
    if [ -n "$faltando" ]; then
        echo "!! submodulos sem conteudo:$faltando" >&2
        echo "   Clone com 'git clone --recurse-submodules', ou rode:" >&2
        echo "     git submodule update --init" >&2
        exit 1
    fi
}

cmd_submodulos() {
    local acao="${1:-}" p br fixado atual remoto
    if [ -n "$acao" ] && [ "$acao" != "atualizar" ]; then
        echo "!! uso: opentes submodulos [atualizar]" >&2; exit 1
    fi
    for p in $(_submodulos); do
        br=$(git config -f .gitmodules --get "submodule.$p.branch" || echo main)
        if [ -z "$(ls -A "$p" 2>/dev/null)" ]; then
            git submodule update --init -- "$p"
        fi
        fixado=$(git ls-files -s -- "$p" | awk '{print substr($2, 1, 7)}')
        atual=$(git -C "$p" rev-parse --short=7 HEAD)
        remoto=$(git -C "$p" ls-remote --heads origin "$br" | awk '{print substr($1, 1, 7)}')
        if [ "$acao" = "atualizar" ] && [ -n "$remoto" ]; then
            git -C "$p" fetch -q origin "$br"
            git -C "$p" checkout -q --detach FETCH_HEAD
            atual=$(git -C "$p" rev-parse --short=7 HEAD)
        fi
        printf "  %-28s %-18s " "$p" "$br"
        if [ -z "$remoto" ]; then
            printf "branch ainda nao criada; "
        else
            printf "ponta %s; " "$remoto"
        fi
        printf "fixado %s, em uso %s" "${fixado:--}" "$atual"
        [ -n "$(git -C "$p" status --porcelain)" ] && printf " (com mudancas locais)"
        printf "\n"
    done
    if [ "$acao" = "atualizar" ]; then
        echo ">> confira com 'opentes market' e registre os commits novos com:"
        echo "     git add teams/ && git commit"
    fi
}

COMMAND="${1:-}"
case "$COMMAND" in
    ""|-h|--help|help) usage; exit 0 ;;
    submodulos) shift; cmd_submodulos "$@"; exit 0 ;;
    market|centralizado|figuras|caso) ;;
    *) echo "!! comando desconhecido: '${COMMAND}' (use opentes --help)" >&2; exit 1 ;;
esac

_exige_submodulos
_cleanup
echo ">> [OpenTES] ${COMMAND} (resultados em output/$SAIDA)"
"cmd_${COMMAND}"
_cleanup
# Os conteineres gravam como root; devolve os arquivos a quem rodou o script.
# A rede do projeto compila o OMNeT++ dentro do submodulo do TSCC (fora do git).
docker run --rm -v "$PWD/output:/o" -v "$PWD/$CASO:/c" \
    -v "$PWD/teams/tscc-com-opentes/omnet-dir:/t" opentes/mosaik:local \
    chown -R "$(id -u):$(id -g)" /o /c /t >/dev/null 2>&1 || true
echo ">> [OpenTES] '${COMMAND}' concluido: ${RESULT}"
