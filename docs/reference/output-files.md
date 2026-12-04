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

O `run.sh` monta a pasta de resultados ao fim de `market`, `centralizado` e
`figuras` (e `./run.sh exportar` a refaz):

| Caminho | O que é |
|---|---|
| `output/<pasta>/` | os resultados, no contrato de entrada da ARGOS |
| `output/compactados/<pasta>.zip` | a mesma pasta compactada, com uma única pasta externa, para enviar ao TSDQ ou abrir na página Mercado Transativo; só com `OPENTES_COMPACTAR=1`, o padrão (no console, "Compactar arquivos?") |
| `output/.execucao/<pasta>/` | pasta escondida com os arquivos como os simuladores gravam, de onde partem `figuras` e `exportar` |

A pasta de resultados contém:

| Caminho | Conteúdo |
|---|---|
| `LEIA-ME.md` | configuração, resultado, como abrir cada arquivo na ARGOS e a lista das figuras |
| `dicionario_de_dados.md`, `metadados.json` | o contrato do pacote: unidades, sinais, identidades, referência temporal, grandezas disponíveis e ausentes, significado dos cenários |
| `eletrico/` | `result_<cenário>.csv` e `topologia_<cenário>.json` de `baseline` e `negociado`, vinculados pelo SHA-256 dos bytes finais do CSV |
| `comunicacao/` | `results_comunicacao.csv` (com `Tempo` em segundos), `msg_trace.csv`, `tscc_links.csv` e, quando a execução registrou o cadastro dos agentes, `config.json`, `links.json` e `posicoes.json`; só com a rede do projeto |
| `mercado/` | `market_series.csv`, `transactions.csv`, `dlmp.csv` e `flexibility.csv`, com as colunas abaixo |
| `figuras/` | as figuras ([Gerar as figuras](../how-to-guides/generate-figures.md#os-arquivos)) |

A exportação (`cli/exportar_tsdq.py`) não cria dado. As colunas do CSV elétrico
usam o nome exato de cada elemento na topologia, e uma coluna sem elemento
correspondente interrompe a exportação. Uma grandeza que o simulador não
registrou, como a potência reativa ou as correntes, fica fora do pacote e é
declarada como ausente no dicionário. O pacote só é gravado depois de passar na
validação (estrutura, unicidade, SHA-256, referências da topologia, fases,
reconciliação comercial e contadores da comunicação).

Em `output/.execucao/<pasta>/` ficam `result_<cenário>.csv` com as colunas originais
do Mosaik, `run.json`, `figuras.npz`, `history.json`, os arquivos do mercado e da
comunicação, `agentes_rede.json` (o nó de rádio de cada agente) e
`configuracao.env`, com as variáveis da execução. O `run.json`, o `figuras.npz`
e o `history.json` só existem ali, e sem eles `figuras` e `exportar` não
funcionam; os demais repetem, com as colunas originais, o que está na pasta de
resultados. Ficam fora dela porque a ARGOS rejeita um `.zip` com os nomes que
reconhece (como `result_negociado.csv`) fora de `mercado/` e `eletrico/`. Ao
apagar uma execução, apague as duas pastas. Pastas geradas antes desta
organização (com `output/bruto/`) passam para ela no próximo comando que as usar.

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
