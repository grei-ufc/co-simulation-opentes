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
| Compactar arquivos? | Sim (padrão) grava também `output/compactados/<pasta>.zip` ao fim de cada comando; Não deixa só a pasta |

`p` restaura os padrões. Cada item corresponde a uma variável de ambiente
([Variáveis de ambiente](../reference/environment-variables.md)).

A configuração fica em `.opentes.env`, fora do git, e vale para a próxima
sessão.

## Uma pasta por configuração

Cada configuração grava numa pasta própria de `output/`, para que uma execução
não apague a outra, e a tela de abertura mostra qual é. O padrão grava em
`output/Co_simulacao_completa/`; com a entrega ideal, a base passa a
`Simulacao_ideal`, e com o canal com perda, a `Simulacao_com_perda`. Cada escolha
fora do padrão acrescenta um sufixo: o Wi-SUN FAN a 50 kbps grava em
`output/Co_simulacao_completa_wisun50k/`, e 5 *cells* no 6TiSCH, em
`output/Co_simulacao_completa_5cells/`. A regra completa está em
[Arquivos de saída](../reference/output-files.md#o-nome-da-pasta), e o nome é o
mesmo de uma execução pela linha de comando com as mesmas variáveis.

## Um estudo pelo console

1. `c`, depois `4` (Rede entre agentes), escolha `1` (OMNeT++), o canal `1`
   (6TiSCH com TSCH), mantenha 2 *cells*, malha e rádio, e volte com `v`.
2. `4` (Fluxo completo). Com a rede no laço do Mosaik, o fluxo leva cerca de
   4 minutos, 3 deles na co-simulação.
3. `s` para o resumo e `f` para as figuras, em `output/Co_simulacao_completa/figuras/`.
