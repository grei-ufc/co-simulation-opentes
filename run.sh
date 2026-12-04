#!/usr/bin/env bash
#
# run.sh - ponto de entrada unico do OpenTES: mercado transativo sobre a IEEE 13.
#
#   ./run.sh               console interativo (cli/console.sh)
#   ./run.sh --help        lista os comandos
#   ./run.sh market        co-simulacao completa (o comando do dia a dia)
#
# Os resultados vao para output/<pasta>/, com o nome tirado da configuracao
# (Co_simulacao_completa no caso padrao; ver _nome_saida) ou o de OPENTES_SAIDA.
# Os simuladores gravam em output/.execucao/<pasta>/ (escondida), e cada
# comando termina montando output/<pasta>/ no contrato de entrada da ARGOS
# (eletrico/, comunicacao/, mercado/, figuras/, metadados e dicionario de
# dados) e, com OPENTES_COMPACTAR=1 (padrao), output/compactados/<pasta>.zip
# (ver cli/exportar_tsdq.py).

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
                  operacao). Grava eletrico/ e, com a rede do projeto,
                  comunicacao/.
  centralizado    A mesma negociacao, sem agentes nem Mosaik, mais a liquidacao,
                  em mercado/. Rapido; e o que alimenta as figuras.
  figuras         As figuras de uma execucao, a partir das saidas dos dois
                  comandos acima, em <resultados>/figuras/.
  exportar        Refaz <resultados>/ e, se compactar, o .zip em
                  output/compactados/, a partir de output/.execucao/<pasta>/
                  (os tres comandos acima ja o fazem ao terminar).
  caso            Regenera o caso IEEE 13 (gen_ieee13_market.py) e as duas
                  matrizes de sensibilidade. So depois de mudar o circuito,
                  as curvas de PV ou a alocacao de armazenamento.
  saida           Mostra o nome da pasta de resultados da configuracao atual.
  submodulos      O codigo de cada time em teams/ (git submodule): o commit
                  fixado e se a branch integration-<time> ja existe.
                  'submodulos atualizar' leva cada um a ponta da sua
                  branch integration-<time>; sem a branch, fica no commit fixado.

Variaveis mais usadas (todas em docker-compose.yaml):
  OPENTES_SAIDA         pasta dos resultados dentro de output/; sem ela, o nome
                        sai da configuracao (Co_simulacao_completa no padrao)
  OPENTES_COMPACTAR     1 (padrao): grava tambem output/compactados/<pasta>.zip;
                        0: so a pasta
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
  MARKET_FASE=0 opentes market              -> Co_simulacao_completa_por_barra
  TISCH_CELLS=5 opentes market              -> Co_simulacao_completa_5cells
  TSCC_CANAL=Link_WiSUN_FAN opentes market  -> Co_simulacao_completa_wisun50k
  TSCC_CANAL=PLC TSCC_TOPOLOGIA=estrela opentes market
                                            -> Co_simulacao_completa_plc_estrela
  NET_BACKEND=ideal opentes market          -> Simulacao_ideal (rapido, sem rede)
  NET_BACKEND=lossy NET_DROP_PROBABILITY=0.05 opentes market
                                            -> Simulacao_com_perda_5pct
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
# Uma pasta por configuracao, para uma execucao nao apagar a outra. A base do
# nome diz a rede entre os agentes:
#   Co_simulacao_completa  o OMNeT++ do TSCC no laco do Mosaik (a rede do projeto)
#   Simulacao_ideal        entrega imediata, sem simulador de rede
#   Simulacao_com_perda    perda sorteada, com a probabilidade no nome
# e cada variavel fora do padrao acrescenta um sufixo, sempre na mesma ordem. O
# padrao nao leva sufixo: por fase, quatro fios, derivacoes pela previsao,
# criterio relativo com 1e-3, um cenario por prosumidor e, na rede do projeto,
# 6TiSCH com TSCH, 2 cells, malha e subestacao pelo radio. OPENTES_SAIDA, quando
# definida, substitui o nome.
_difere() { awk -v a="$1" -v b="$2" 'BEGIN { exit !((a + 0) != (b + 0)) }'; }

_nome_saida() {
    local s c
    local -a canais
    case "${NET_BACKEND:-omnet}" in
        ideal) s=Simulacao_ideal ;;
        lossy) s="Simulacao_com_perda_$(awk -v p="${NET_DROP_PROBABILITY:-0}" \
                   'BEGIN { printf "%g", p * 100 }')pct" ;;
        *)     s=Co_simulacao_completa ;;
    esac
    # Mercado
    if [ "${MARKET_FASE:-1}" = "0" ]; then s+=_por_barra
    elif [ "${MARKET_DISPOSITIVO:-independente}" = "equilibrado" ]; then s+=_3fios; fi
    [ "${MARKET_REGULADOR:-previsao}" = "neutro" ] && s+=_reg_neutro
    if [ "${MARKET_CRITERIO:-relativo}" = "absoluto" ]; then
        s+=_absoluto
        _difere "${MARKET_EPS:-1e-3}" 1e-3 && s+="_eps${MARKET_EPS}"
    else
        _difere "${MARKET_EPS_REL:-1e-3}" 1e-3 && s+="_erel${MARKET_EPS_REL}"
    fi
    [ "${MARKET_SCENARIOS:-1}" != "1" ] && s+="_${MARKET_SCENARIOS}cenarios"
    _difere "${MARKET_ALPHA:-0.6}" 0.6 && s+="_alfa${MARKET_ALPHA}"
    [ "${MARKET_STORAGE_PF:-none}" != "none" ] && s+="_fp${MARKET_STORAGE_PF}"
    _difere "${MARKET_V_BACKOFF:-1e-3}" 1e-3 && s+="_recuo${MARKET_V_BACKOFF}"
    _difere "${MARKET_V_ACAO_MIN:-0.971}" 0.971 && s+="_acaomin${MARKET_V_ACAO_MIN}"
    _difere "${MARKET_V_ACAO_MAX:-1.03}" 1.03 && s+="_acaomax${MARKET_V_ACAO_MAX}"
    [ "${MARKET_REALIZED:-1}" = "0" ] && s+=_demanda_prevista
    [ "${MARKET_REALIZED_MODE:-perturb}" != "perturb" ] && s+="_real_${MARKET_REALIZED_MODE}"
    _difere "${MARKET_REALIZED_SPREAD:-0.10}" 0.10 && s+="_desvio${MARKET_REALIZED_SPREAD}"
    [ "${MARKET_REALIZED_DAY:-9}" != "9" ] && s+="_dia${MARKET_REALIZED_DAY}"
    [ "${MARKET_MAX_ROUNDS:-150}" != "150" ] && s+="_max${MARKET_MAX_ROUNDS}rodadas"
    [ "${NET_MESSAGE_SIZE:-real}" = "declarado" ] && s+=_tam_declarado
    # Rede do projeto (OMNeT++)
    if [ "${NET_BACKEND:-omnet}" = "omnet" ]; then
        IFS=',' read -ra canais <<< "${TSCC_CANAL:-Link_6TiSCH_TSCH}"
        for c in "${canais[@]}"; do
            case "$c" in
                Link_6TiSCH_TSCH) [ "${#canais[@]}" -gt 1 ] && s+=_6tisch ;;
                Link_WiSUN_FAN)   s+="_wisun$(( ${TISCH_RATE_BPS:-50000} / 1000 ))k" ;;
                RFMesh)           s+=_rfmesh ;;
                PLC)              s+=_plc ;;
                Link_4G)          s+=_4g ;;
                Link_5G)          s+=_5g ;;
                Link_Wired)       s+=_cabo ;;
                *)                s+="_$c" ;;
            esac
        done
        case ",${TSCC_CANAL:-Link_6TiSCH_TSCH}," in
            *,Link_6TiSCH_TSCH,*) [ "${TISCH_CELLS:-2}" != "2" ] && s+="_${TISCH_CELLS}cells" ;;
        esac
        [ "${TSCC_TOPOLOGIA:-malha}" = "estrela" ] && s+=_estrela
        [ "${TSCC_SUBESTACAO:-radio}" = "cabo" ] && s+=_sub_cabo
        [ "${TSCC_SEMENTE:-0}" != "0" ] && s+="_semente${TSCC_SEMENTE}"
        [ -n "${TSCC_ENLACES:-}" ] && s+="_enlaces_$(basename "$TSCC_ENLACES" .csv)"
    fi
    echo "$s"
}

SAIDA="${OPENTES_SAIDA:-$(_nome_saida)}"
if [ "${1:-}" = "saida" ]; then echo "$SAIDA"; exit 0; fi
case "$SAIDA" in
    compactados|console) echo "!! '$SAIDA' e reservado em output/; escolha outro OPENTES_SAIDA" >&2; exit 1 ;;
esac
# O que os simuladores gravam fica em output/.execucao/<pasta>/, fora da pasta
# de resultados, porque a ARGOS rejeita os nomes que reconhece fora do lugar. Os
# comandos figuras e exportar partem desses arquivos (o run.json e o figuras.npz
# so existem ali).
BRUTO="/app/output/.execucao/$SAIDA"
export MOSAIK_OUTPUT_DIR="$BRUTO"
# A rede padrao e a do projeto: o OMNeT++ do TSCC, alcancado pelo simulador de
# comunicacao no laco do Mosaik. `ideal` e `lossy` ficam para testes rapidos.
export NET_BACKEND="${NET_BACKEND:-omnet}"
export NET_TIME_SCALE="${NET_TIME_SCALE:-0.02}"
export MARKET_RUN_DIR="$BRUTO"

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
        export NET_TRACE="$BRUTO/msg_trace.csv"
        export TSCC_LINKS_CSV="/output/.execucao/$SAIDA/tscc_links.csv"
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
    _exportar
    RESULT="output/$SAIDA/"
}

cmd_centralizado() {
    _exige_cplex
    _garante_sensibilidade
    docker compose run --rm --no-deps -w /tmp -e PYTHONPATH=/market pade \
        sh -c "python -m market_opentes.dual --config /grid-data/13Bus/config.json \
               --max-rounds 300 --scenarios ${MARKET_SCENARIOS:-1} \
               --settle-dir $BRUTO \
               --out $BRUTO/history.json"
    _exportar
    RESULT="output/$SAIDA/"
}

cmd_figuras() {
    # A figura de PER usa o levantamento da rede que a execucao
    # simulou, quando existe; senao, o tisch_links.csv do caso.
    local enlaces=()
    [ -f "output/.execucao/$SAIDA/tscc_links.csv" ] && enlaces=(--links "$BRUTO/tscc_links.csv")
    # O caso fica fora de /app, que e a pasta do cenario montada do host.
    docker compose run --rm --no-deps -v "$PWD/teams/tteso-market-opentes:/market:ro" \
        -v "$PWD/$CASO:/caso:ro" \
        -e PYTHONPATH=/market -e MARKET_GRID_DIR=/caso \
        -e MARKET_DATA_DIR=/caso -e MPLCONFIGDIR=/tmp \
        mosaik python -m market_opentes.figuras --resultados "$BRUTO" \
        --out-dir "/app/output/$SAIDA/figuras" "${enlaces[@]}"
    _exportar
    RESULT="output/$SAIDA/figuras/"
}

# A configuracao da execucao, que o LEIA-ME.md descreve. $1 = 1 para sobrescrever.
_grava_config() {
    local arq="output/.execucao/$SAIDA/configuracao.env" par k
    [ "$1" = 1 ] || [ ! -f "$arq" ] || return 0
    {
        echo "# Configuracao com que esta pasta foi gerada (run.sh)."
        for par in NET_BACKEND=omnet NET_DROP_PROBABILITY=0 MARKET_FASE=1 \
                   MARKET_DISPOSITIVO=independente MARKET_REGULADOR=previsao \
                   MARKET_CRITERIO=relativo MARKET_EPS=1e-3 MARKET_EPS_REL=1e-3 \
                   MARKET_SCENARIOS=1 MARKET_ALPHA=0.6 MARKET_STORAGE_PF=none \
                   MARKET_V_BACKOFF=1e-3 MARKET_V_ACAO_MIN=0.971 MARKET_V_ACAO_MAX=1.03 \
                   MARKET_REALIZED=1 MARKET_REALIZED_MODE=perturb MARKET_REALIZED_SPREAD=0.10 \
                   MARKET_REALIZED_DAY=9 MARKET_MAX_ROUNDS=150 NET_MESSAGE_SIZE=real \
                   TSCC_CANAL=Link_6TiSCH_TSCH TISCH_CELLS=2 TISCH_RATE_BPS=50000 \
                   TSCC_TOPOLOGIA=malha TSCC_SUBESTACAO=radio TSCC_SEMENTE=0 \
                   TSCC_ENLACES= MARKET_ROUND_TIMEOUT=; do
            k="${par%%=*}"
            echo "$k=${!k:-${par#*=}}"
        done
    } > "$arq"
}

# Pastas de versoes anteriores: os arquivos da execucao em output/bruto/<pasta>/,
# em <pasta>/bruto/ ou soltos na raiz vao para output/.execucao/<pasta>/.
_migra_bruto() {
    local d="output/$SAIDA" b="output/.execucao/$SAIDA" f v
    for v in "output/bruto/$SAIDA" "$d/bruto"; do
        if [ -d "$v" ]; then
            find "$v" -maxdepth 1 -type f -exec mv -t "$b" {} +
            rmdir "$v"
        fi
    done
    rmdir output/bruto 2>/dev/null || true
    for f in result_baseline.csv result_negociado.csv run.json msg_trace.csv tscc_links.csv \
             figuras.npz history.json; do
        [ -f "$d/$f" ] && mv "$d/$f" "$b/$f"
    done
    return 0
}

# Monta output/<pasta>/ no contrato da ARGOS a partir de output/.execucao/<pasta>/
# e, com OPENTES_COMPACTAR=1 (padrao), output/compactados/<pasta>.zip
# (cli/exportar_tsdq.py).
_exportar() {
    local zip=()
    _grava_config 0
    if [ "${OPENTES_COMPACTAR:-1}" != "0" ]; then
        zip=(--compactar /app/output/compactados)
        echo ">> exportando output/$SAIDA/ e output/compactados/$SAIDA.zip"
    else
        echo ">> exportando output/$SAIDA/ (sem compactar)"
    fi
    docker compose run --rm --no-deps -v "$PWD/cli:/cli:ro" -v "$PWD/output:/app/output" \
        -e OPENTES_DATA="$(date +%d/%m/%Y)" grid \
        python /cli/exportar_tsdq.py "/app/output/$SAIDA" "$BRUTO" \
        --caso /app/data/13Bus "${zip[@]}" 2>&1 \
        | grep -v -E "DSS:|^Waiting|Job done|^>>|Container .*(Creat|Start)"
}

cmd_exportar() {
    _exportar
    RESULT="output/$SAIDA/"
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
    market|centralizado|figuras|exportar|caso) ;;
    *) echo "!! comando desconhecido: '${COMMAND}' (use opentes --help)" >&2; exit 1 ;;
esac

_exige_submodulos
mkdir -p "output/$SAIDA" "output/.execucao/$SAIDA"
_migra_bruto
case "$COMMAND" in market|centralizado) _grava_config 1 ;; esac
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
