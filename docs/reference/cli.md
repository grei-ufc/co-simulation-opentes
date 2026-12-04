# CLI

O ponto de entrada é o `run.sh`, na raiz. Com o link da
[Instalação](../getting-started/installation.md#o-comando-opentes-opcional), o
mesmo script responde como `opentes`, de qualquer pasta.

## Uso

```text
opentes             console interativo, com menu
opentes <comando>
opentes --help      lista os comandos e as variáveis mais usadas
```

Sem argumentos, num terminal interativo, abre o console
([Usando o console](../tutorials/console.md)). `opentes console` faz o mesmo
explicitamente.

## Comandos

| Comando | O que faz | Grava | Tempo |
|---|---|---|---|
| `market` | co-simulação completa, em duas passadas sobre a mesma demanda realizada: `baseline` (programação dos prosumidores, sem mecanismo) e `negociado` (negociação multiagente e fase de operação) | `eletrico/` e, com a rede do projeto, `comunicacao/` | ~3 min com a rede do projeto; ~1 min com `NET_BACKEND=ideal` |
| `centralizado` | a mesma negociação, sem agentes nem mosaik, mais a liquidação | `mercado/` | ~1 min |
| `figuras` | as figuras a partir das saídas dos dois comandos acima | `figuras/` | segundos |
| `exportar` | refaz `output/<pasta>/` e, com `OPENTES_COMPACTAR=1` (padrão), `output/compactados/<pasta>.zip` a partir de `output/.execucao/<pasta>/`, o que os três comandos acima já fazem ao terminar | `output/<pasta>/`, `output/compactados/` | segundos |
| `caso` | regenera o caso IEEE 13 e as duas matrizes de sensibilidade | `teams/tsre-der-opentes/data/13Bus/` | ~1 min |

`market` e `centralizado` exigem o `CPLEX_HOME` e geram a matriz de
sensibilidade da formulação em uso, se ela faltar. O que cada pasta contém está
em [Arquivos de saída](output-files.md#a-pasta-de-uma-execucao).

## Pasta de resultados

Cada configuração grava numa pasta própria de `output/`. No padrão, a pasta é
`output/Co_simulacao_completa/`, e cada variável fora do padrão acrescenta um
sufixo, como `_por_barra` ou `_5cells`. A regra completa está em
[Arquivos de saída](output-files.md#o-nome-da-pasta). `./run.sh saida` mostra o
nome da configuração atual, e `OPENTES_SAIDA`, quando definida, substitui o nome.

## Exemplos

```bash
export CPLEX_HOME=$HOME/IBM/CPLEX_Studio2211/cplex
opentes centralizado && opentes market && opentes figuras
MARKET_FASE=0 opentes market                       # Co_simulacao_completa_por_barra
TISCH_CELLS=5 opentes market                       # Co_simulacao_completa_5cells
TSCC_CANAL=Link_WiSUN_FAN opentes market           # Co_simulacao_completa_wisun50k
TSCC_CANAL=PLC TSCC_TOPOLOGIA=estrela opentes market  # Co_simulacao_completa_plc_estrela
NET_BACKEND=ideal opentes market                   # Simulacao_ideal
```

Qualquer variável de [Variáveis de ambiente](environment-variables.md) vale na
frente do comando.

## Como o `run.sh` executa

- Antes e depois de cada comando, encerra os contêineres e a rede do compose
  (`docker compose down --remove-orphans`).
- No `market`, sobe o `omnet` e espera a mensagem `[TSCC] pronto` (só com
  `NET_BACKEND=omnet`), depois `grid`, `collector`, `pade` e `comunicacao`, e só
  então o `mosaik`. A prontidão de cada um é lida no log, nunca testada por TCP.
- Ao final, devolve a posse de `output/` e do caso a quem rodou o script, porque
  os contêineres gravam como root.
