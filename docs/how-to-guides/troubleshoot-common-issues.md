# Problemas comuns

## `!! CPLEX nao encontrado`

O `run.sh` não encontrou `$CPLEX_HOME/bin/x86-64_linux/cplex`. Defina a variável
com a pasta `cplex` da instalação, a que contém `bin/`.

```bash
export CPLEX_HOME=$HOME/IBM/CPLEX_Studio2211/cplex
```

No console, use `c` e o item "Caminho do CPLEX", que fica guardado em
`.opentes.env`.

## `!! timeout aguardando os agentes PADE` (ou o coletor, ou o OMNeT++)

O `run.sh` espera que cada contêiner informe no log que está pronto, por até
120 s para os agentes, 60 s para o coletor, 120 s para o simulador de
comunicação e 900 s para o OMNeT++, que compila na primeira vez. Quando esse
tempo se esgota, em geral um dos passos abaixo resolve.

1. Veja o log do serviço com `docker compose logs pade` (ou `collector`,
   `comunicacao`, `omnet`).
2. Encerre o que restou de uma execução anterior, com a tecla `x` no console ou
   com `docker compose down --remove-orphans`.
3. Se um Dockerfile ou uma dependência mudou, reconstrua as imagens com
   `docker compose build`.

## Um simulador encerra logo depois de subir

Os simuladores `--remote` (`grid`, `collector` e `comunicacao`) aceitam uma única
conexão Mosaik e encerram depois dela. Um teste de prontidão por TCP, um `nc` ou
um `curl` na porta consome essa conexão e encerra o simulador. Não sonde as
portas, porque o `run.sh` detecta a prontidão pelo log e sobe contêineres novos
a cada passada.

## Segfault do OpenDSS no contêiner

A engine do OpenDSS da imagem falha se o contêiner não rodar como root. Não use
`--user` no `docker compose run`. O `run.sh` roda como root e devolve a posse dos
arquivos de `output/` a quem o chamou, ao final.

## A negociação parece parada

Com a rede do projeto, o atraso das mensagens é tempo simulado, e a negociação
do dia seguinte termina em cerca de 2 minutos. Ela só espera em relógio real
quando uma mensagem se perde, caso em que o agente aguarda `MARKET_ROUND_TIMEOUT`
(15 s) antes de retransmitir. Nos canais de taxa fixa (`RFMesh`, `PLC`...), com
perda pela distância, essa espera pode somar muitos minutos, e o andamento
aparece em `docker compose logs pade`.

## Wi-SUN a 300 kbps não fecha

O resultado é esperado na IEEE 13. Com a sensibilidade menor, a rede fica com 38
enlaces, a ligação da subestação ao resto do alimentador depende de enlaces com
PER alto, assinaturas do despacho se perdem e o concentrador esgota as
retentativas na operação. A negociação pode até convergir, mas o despacho termina
no tempo limite. Use 50 ou 150 kbps
([Resultados](../results.md#comparacao-de-redes-numero-de-cells-da-6tisch-e-wi-sun-fan)).

## Figuras faltando

Cada figura é omitida quando falta o arquivo de que depende, com a mensagem
`sem <arquivo>; pulando ...`. Rode `centralizado` e `market` na mesma
configuração antes de `figuras`
([Gerar as figuras](generate-figures.md#de-qual-execucao)).

## Resultados de configurações diferentes misturados

Cada configuração grava numa pasta própria, com o nome tirado das variáveis
([o nome da pasta](../reference/output-files.md#o-nome-da-pasta)). A mistura só
acontece quando a mesma `OPENTES_SAIDA` é usada para configurações diferentes, ou
com uma variável que não entra no nome, como `MARKET_ROUND_TIMEOUT`, que não
altera o resultado. O `run.json` registra a configuração com que foi gerado
(`config`), o que permite conferir de onde veio cada arquivo.
