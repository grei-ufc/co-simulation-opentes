# Regenerar o caso IEEE 13

O caso de mercado em `teams/tsre-der-opentes/data/13Bus/` é gerado a partir
do circuito oficial. Só é preciso regenerá-lo depois de mudar o circuito, as
curvas de PV ou a alocação de armazenamento.

## Tudo de uma vez

```bash
./run.sh caso
```

O comando executa o `gen_ieee13_market.py` e gera as duas matrizes de sensibilidade
(`sensitivity_day.npz`, por barra, e `sensitivity_fase.npz`, por fase). Leva
cerca de um minuto.

O `centralizado` e o `market` também geram as matrizes quando elas faltam, ou
quando foram geradas por uma versão anterior, sem as derivações do regulador.

## Passo a passo, pela imagem do grid

```bash
docker compose build grid

# o caso, a partir do circuito oficial e das curvas de PV
docker compose run --rm --no-deps grid python src/simulators/gen_ieee13_market.py

# a matriz por fase (sem --por-fase, a por barra)
docker compose run --rm --no-deps -e GRID_DIR=/app/data/13Bus grid \
  python src/simulators/sensitivity.py day --por-fase \
  --load-csv /app/data/13Bus/load_kw.csv --pv-csv /app/data/13Bus/pv_kw.csv \
  --out /app/data/13Bus/sensitivity_fase.npz
```

## As curvas de PV

Se as estações solares de `teams/tsre-der-opentes/data/InfoPV/` mudarem, refaça
as curvas antes de regenerar o caso.

```bash
docker compose run --rm --no-deps grid python src/simulators/pv_creator.py
```

## O que muda e o que não

O circuito oficial (`IEEE13Nodeckt*.dss`, `IEEELineCodes.dss`,
`LoadShape.dss`), as curvas de PV (`ieee13_*_5min.*`, saídas do `pv_creator`) e o
preço spot (`spot_price.csv`) não são gerados e ficam como estão. A lista
completa está em [Arquivos de dados](../reference/data-files.md).

Na co-simulação, o caso do TSRE é a única cópia, e os agentes, o mercado e o
OMNeT++ o leem de `teams/tsre-der-opentes/data/13Bus/`. O `main` do
`tteso-market-opentes` ainda guarda uma cópia em `market_opentes/dados/ieee13/`
para o mercado isolado, que precisa ser atualizada à parte depois de uma
regeneração.
