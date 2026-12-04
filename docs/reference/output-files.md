# Arquivos de saída

Cada execução grava em `output/<pasta>/`, com uma pasta por configuração, para
que uma execução não apague a outra. A pasta `output/` fica fora do git.

## O nome da pasta

O `run.sh` monta o nome a partir da configuração (`_nome_saida`), e o console usa
o mesmo nome. A base diz a rede entre os agentes:

| Base | Rede |
|---|---|
| `Co_simulacao_completa` | o OMNeT++ do TSCC no laço do Mosaik (`NET_BACKEND=omnet`, a rede do projeto) |
| `Simulacao_ideal` | entrega imediata, sem simulador de rede (`NET_BACKEND=ideal`) |
| `Simulacao_com_perda_<p>pct` | perda sorteada, com a probabilidade em porcentagem (`NET_BACKEND=lossy`) |

A configuração padrão não leva sufixo: análise por fase, inversor de quatro fios,
derivações do regulador pela previsão, critério relativo com 10⁻³, um cenário por
prosumidor e, na rede do projeto, 6TiSCH com TSCH, 2 *cells*, malha e subestação
pelo rádio. Cada variável fora do padrão acrescenta um sufixo, nesta ordem:

| Sufixo | Variável |
|---|---|
| `_por_barra` | `MARKET_FASE=0` |
| `_3fios` | `MARKET_DISPOSITIVO=equilibrado` |
| `_reg_neutro` | `MARKET_REGULADOR=neutro` |
| `_absoluto`, `_eps<valor>` | `MARKET_CRITERIO=absoluto` e `MARKET_EPS` diferente de 1e-3 |
| `_erel<valor>` | `MARKET_EPS_REL` diferente de 1e-3 |
| `_<n>cenarios` | `MARKET_SCENARIOS` diferente de 1 |
| `_alfa<valor>`, `_fp<valor>` | `MARKET_ALPHA` e `MARKET_STORAGE_PF` |
| `_recuo<valor>`, `_acaomin<valor>`, `_acaomax<valor>` | `MARKET_V_BACKOFF`, `MARKET_V_ACAO_MIN` e `MARKET_V_ACAO_MAX` |
| `_demanda_prevista`, `_real_<modo>`, `_desvio<valor>`, `_dia<n>` | `MARKET_REALIZED=0`, `MARKET_REALIZED_MODE`, `MARKET_REALIZED_SPREAD` e `MARKET_REALIZED_DAY` |
| `_max<n>rodadas` | `MARKET_MAX_ROUNDS` diferente de 150 |
| `_tam_declarado` | `NET_MESSAGE_SIZE=declarado` |
| `_wisun50k`, `_rfmesh`, `_plc`, `_4g`, `_5g`, `_cabo` | `TSCC_CANAL` (o Wi-SUN com a taxa de `TISCH_RATE_BPS`) |
| `_<n>cells` | `TISCH_CELLS` diferente de 2, no 6TiSCH |
| `_estrela` | `TSCC_TOPOLOGIA=estrela` |
| `_sub_cabo` | `TSCC_SUBESTACAO=cabo` |
| `_semente<n>`, `_enlaces_<arquivo>` | `TSCC_SEMENTE` e `TSCC_ENLACES` |

Exemplos: `TISCH_CELLS=5` grava em `Co_simulacao_completa_5cells`; `MARKET_FASE=0`
com a entrega ideal, em `Simulacao_ideal_por_barra`; RF Mesh em estrela com a
subestação por cabo, em `Co_simulacao_completa_rfmesh_estrela_sub_cabo`. O comando
`./run.sh saida` mostra o nome da configuração atual, e `OPENTES_SAIDA`, quando
definida, substitui o nome.

## A pasta de uma execução

Cada pasta segue a divisão que o TSDQ usa na ARGOS, com um `LEIA-ME.md` que
descreve a configuração da execução, o resultado e cada arquivo. O `run.sh`
monta a pasta ao fim de `market`, `centralizado` e `figuras`, e
`./run.sh exportar` a refaz a partir de `bruto/`.

| Pasta | Conteúdo | Comando |
|---|---|---|
| `LEIA-ME.md` | configuração, resultado, como abrir cada arquivo na ARGOS e a lista das figuras | todos |
| `eletrico/` | `result_baseline.csv` e `result_negociado.csv` no formato da ARGOS (tensão por fase, potência de cada barra e porta e derivação dos reguladores a cada 15 min) e `topologia_<caso>.json`, vinculada ao CSV pelo SHA-256 | `market` |
| `comunicacao/` | `results_comunicacao.csv` (página Comunicação da ARGOS), `msg_trace.csv` (uma linha por mensagem, com remetente, destino, tamanho, atraso e perda) e `tscc_links.csv` (os enlaces da rede simulada, com distância, RSSI e PER); só com a rede do projeto | `market` |
| `mercado/` | `dlmp.csv`, `flexibility.csv`, `transactions.csv` e `market_series.csv`, com as colunas abaixo | `centralizado` |
| `figuras/` | as figuras ([Gerar as figuras](../how-to-guides/generate-figures.md#os-arquivos)) | `figuras` |
| `bruto/` | os arquivos como os simuladores gravam, que o `run.sh` usa para refazer as figuras e a exportação | `market` e `centralizado` |

Em `bruto/` ficam `result_<caso>.csv` com as colunas originais do Mosaik,
`run.json` (configuração, histórico da negociação distribuída, registro de cada
janela da operação, tempo de rede por ciclo e retransmissões), `figuras.npz` e
`history.json` (a negociação centralizada, rodada a rodada), as cópias dos
arquivos de `mercado/` e da comunicação, e `configuracao.env`, com as variáveis
da execução. Pastas geradas antes desta organização, com tudo na raiz, passam
para ela no próximo comando que as usar.

Fora das pastas de resultado, `output/console/` guarda a saída completa de cada
execução feita pelo console.

## Colunas

| Arquivo | Colunas |
|---|---|
| `transactions.csv` | `node`, `market`, `energy_kwh`, `price_eur_mwh`, `cost_eur` |
| `market_series.csv` | `node`, `t`, `bilateral_kw`, `spot_kw`, `spot_eur_mwh`, `bilateral_eur_mwh` |
| `dlmp.csv` | `node`, `fase`, `t`, `dlmp_signal`, `spot_eur_mwh`, `adder_signal` |
| `flexibility.csv` | `node`, `fase`, `energy_shifted_kwh`, `net_shift_kwh`, `value_signal`, `dlmp_mean_signal`, `dlmp_max_signal` |
| `history.json` | uma entrada por rodada: `round`, `d_lambda_max`, `residual_max`, `residual_rms`, `residual_rel_max`, `lambda_max`, `v_min`, `v_max`, `violations`, `seconds` |

A coluna `fase` só existe na análise por fase, em que as chaves do armazenamento
são as portas (`671.A`). As colunas de preço saem com o sufixo `_signal`
enquanto `MARKET_CK_EUR` não for calibrado, porque o preço sombra não está em
unidade monetária ([O modelo de mercado](../explanation/market-model.md)).
