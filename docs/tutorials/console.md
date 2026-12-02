# Usando o console

O console é a forma usual de operar a plataforma. Ele mostra se o ambiente está
pronto, guarda a configuração entre sessões e acompanha cada execução. Como ele
apenas chama o `run.sh`, tudo o que faz também funciona por linha de comando
([CLI](../reference/cli.md)).

## Abrir

```bash
./run.sh          # ou opentes, com o link da Instalação
```

A tela inicial mostra o logo, o estado do ambiente (Docker, imagens, CPLEX e as
matrizes do caso), a configuração atual e o menu.

## O menu

| Tecla | O que faz |
|---|---|
| `1` | co-simulação completa: agentes, rede elétrica e operação |
| `2` | negociação centralizada, sem agentes, com liquidação |
| `3` | figuras, a partir dos resultados |
| `4` | fluxo completo: 2, depois 1, depois 3 |
| `5` | regenerar o caso IEEE 13 e as matrizes |
| `c` | configurar (abaixo) |
| `r` | refazer o último comando |
| `s` | resumo dos resultados da configuração atual |
| `l` | log da última execução |
| `f` | abrir a pasta das figuras |
| `d` | documentação (abre este site) |
| `b` | construir as imagens (`docker compose build`) |
| `x` | reiniciar o ambiente, encerrando contêineres presos |
| `h` | atalhos de linha de comando |
| `q` | sair |

Durante uma execução, a tela mostra a etapa, a rodada da negociação com o
desacordo relativo e, na operação, a hora do dia. A saída completa vai para
`output/console/`. Ctrl+C interrompe e limpa os contêineres.

## Configurar

A tecla `c` abre a configuração:

| Item | Opções |
|---|---|
| Formulação | por fase (padrão) ou por barra |
| Inversor | quatro fios (padrão) ou três fios; só na análise por fase |
| Regulador | derivações pela previsão (padrão) ou neutro |
| Rede entre agentes | OMNeT++, a rede do projeto (padrão), com canal (6TiSCH com TSCH e 1 a 20 *cells*, Wi-SUN FAN a 50, 150 ou 300 kbps, RF Mesh, PLC, 4G, 5G ou cabo), topologia (malha ou estrela) e subestação (rádio ou cabo); ideal; ou com perda, em % por mensagem |
| Critério de parada | relativo (padrão) ou absoluto |
| Tolerância | `ε_rel` do critério relativo ou `ε` do absoluto |
| Cenários do prosumidor | 1 (determinístico) ou 3 |
| Caminho do CPLEX | a pasta que contém `bin/` |

`p` restaura os padrões. Cada item corresponde a uma variável de ambiente
([Variáveis de ambiente](../reference/environment-variables.md)).

A configuração fica em `.opentes.env`, fora do git, e vale para a próxima
sessão.

## Uma pasta por configuração

Cada configuração grava numa pasta própria de `output/`, para que uma execução
não apague a outra. O nome é montado com as partes abaixo.

| Parte | Quando |
|---|---|
| `market` | análise por fase |
| `market_por_no` | análise por barra |
| `_equilibrado` | inversor de três fios |
| `_6tisch`, `_wisun`, `_rfmesh`, `_plc`, `_4g`, `_5g`, `_cabo` | o canal da rede do projeto, com `_c5`, `_c20`... quando o 6TiSCH não usa 2 *cells* e `_50k`, `_150k`... com a taxa do Wi-SUN FAN |
| `_estrela`, `_cabo` | topologia em estrela e subestação por cabo, quando não são as padrão |
| `_perda` | canal com perda |

Sem `_6tisch`... no nome, a execução foi com a entrega ideal. Por exemplo, por
fase com Wi-SUN FAN a 50 kbps grava em `output/market_wisun_50k/`.
Fora do console, a variável `OPENTES_SAIDA` escolhe a pasta.

## Um estudo pelo console

1. `c`, depois `4` (Rede entre agentes), escolha `1` (OMNeT++), o canal `1`
   (6TiSCH com TSCH), mantenha 2 *cells*, malha e rádio, e volte com `v`.
2. `4` (Fluxo completo). Com a rede no laço do Mosaik, o fluxo leva cerca de
   4 minutos, 3 deles na co-simulação.
3. `s` para o resumo e `f` para as figuras, em `output/market_6tisch/figuras/`.
