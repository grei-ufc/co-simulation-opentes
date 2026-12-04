# Primeira Simulação

Este passo a passo executa o estudo completo do cenário padrão, com análise por
fase, inversor de quatro fios, regulador nas derivações da previsão e as
mensagens entre os agentes pela rede do projeto (o OMNeT++ do TSCC, com o 6TiSCH
com TSCH). Ele pressupõe a [Instalação](installation.md) concluída e o
`CPLEX_HOME` definido.

## 1. A negociação centralizada

```bash
./run.sh centralizado
```

O comando executa a decomposição dual num laço único, sem agentes nem Mosaik, e
grava a liquidação. Leva cerca de um minuto. Na primeira vez, antes de começar, o
`run.sh` gera a matriz de sensibilidade por fase
(`teams/tsre-der-opentes/data/13Bus/sensitivity_fase.npz`).

O terminal mostra uma linha por rodada, com o desacordo entre o concentrador e o
DSO, o preço sombra máximo e as tensões mínima e máxima previstas, e termina com
a linha abaixo.

```
convergiu em 42 rodadas (|x-y|/Pmax = 9.05e-04 <= 1e-03)
```

## 2. A co-simulação

```bash
./run.sh market
```

O `run.sh` sobe os contêineres na ordem necessária e executa duas passadas
sobre a mesma demanda realizada. Na linha de base (`baseline`), os prosumidores
executam a programação que propuseram, sem negociação. Na passada negociada
(`negociado`), os agentes negociam no primeiro passo do Mosaik e, nos 96 passos
de 15 minutos seguintes, o DSO verifica e corrige o desvio da demanda
realizada.

Leva cerca de 3 minutos com a rede do projeto, ou cerca de um minuto com
`NET_BACKEND=ideal ./run.sh market`, sem rede, que grava em `output/Simulacao_ideal/`.
Ao fim, `output/Co_simulacao_completa/` tem um `LEIA-ME.md`, as tensões e
potências em `eletrico/` e, com a rede, o traço das mensagens em `comunicacao/`
([Arquivos de saída](../reference/output-files.md#a-pasta-de-uma-execucao)).

## 3. As figuras

```bash
./run.sh figuras
```

As figuras ficam em `output/Co_simulacao_completa/figuras/`, e a primeira a abrir é a
`tensao_operacao.png`, com a tensão de cada fase de cada barra ao longo do dia na
co-simulação. Na análise por fase, só 9 leituras passam de 1,03 pu, e nenhuma
passa de 1,031 pu.

## O que conferir

| Saída | Valor esperado |
|---|---|
| rodadas da negociação | 42 |
| leituras de fase acima de 1,03 pu (negociado) | 9 |
| leituras abaixo de 0,97 pu (negociado) | 28 |
| leituras fora da ANSI C84.1 faixa A (negociado) | 0 |

Os números vêm de [Resultados](../results.md), que também traz a comparação
com a análise por barra. A lista completa de arquivos está em
[Arquivos de saída](../reference/output-files.md).

## Próximos passos

- [Usando o console](../tutorials/console.md) mostra o mesmo fluxo pelo menu,
  com a configuração guardada entre sessões.
- [Comparando formulações](../tutorials/compare-formulations.md) compara as
  análises por barra, por fase e com inversor de três fios.
- [Redes de comunicação](../tutorials/communication-networks.md) repete a
  negociação com as mensagens passando pela 6TiSCH, pelo Wi-SUN FAN e pelos
  canais de taxa fixa.
