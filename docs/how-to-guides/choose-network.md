# Escolher a rede de comunicação

A rede padrão é a do projeto (`NET_BACKEND=omnet`), com o simulador de
comunicação do TSCC no laço do Mosaik consultando o OMNeT++ e o canal 6TiSCH com
TSCH da tese. `TSCC_CANAL`, `TSCC_TOPOLOGIA` e `TSCC_SUBESTACAO` trocam o canal,
a topologia e a subestação, e os backends `ideal` e `lossy` servem a testes
rápidos, de modo que a escolha depende da pergunta do estudo.

## Qual backend

| Pergunta | Backend | Variáveis |
|---|---|---|
| o mercado converge e o que ele faz com a tensão, rápido? | `ideal` | nenhuma |
| a negociação sobrevive a mensagens perdidas? | `lossy` | `NET_DROP_PROBABILITY` |
| quanto tempo a negociação gasta numa rede de rádio com o MAC modelado? | `omnet` (padrão), `TSCC_CANAL=Link_6TiSCH_TSCH` | `TISCH_CELLS` |
| uma rede de medição inteligente atual fica dentro do orçamento? | `omnet`, `TSCC_CANAL=Link_WiSUN_FAN` | `TISCH_RATE_BPS` |
| e com outra tecnologia (RF Mesh, PLC, 4G, 5G, cabo)? | `omnet`, `TSCC_CANAL=RFMesh`, `PLC`, `Link_4G`, `Link_5G` ou `Link_Wired` | `TSCC_TOPOLOGIA`, `TSCC_SUBESTACAO` |

Com `omnet`, o atraso de cada mensagem é tempo simulado pelo OMNeT++, sem espera
em relógio real, e por isso a negociação com a 6TiSCH, que soma horas de rede,
termina em poucos minutos. `NET_TIME_SCALE` só vale para o `lossy`.

## Cells por enlace na 6TiSCH

```bash
TISCH_CELLS=2 ./run.sh market    # output/Co_simulacao_completa_2cells/
```

Cada *cell* leva um quadro de 127 bytes por *slotframe* de 4,04 s, e o tempo de
rede cai na proporção do número de *cells*. O ciclo 3 só fica dentro dos 300 s a
partir de 4 *cells*, e o padrão, 5, deixa folga de 28%. Acima de 7, o
concentrador não cabe nos 101 *timeslots* do *slotframe*, limite que o modelo não
verifica. O console aceita de 1 a 20 para estudos de sensibilidade; a conta está
em [A rede de comunicação](../explanation/communication-network.md#quantas-cells-por-enlace).

## Taxa do Wi-SUN FAN

```bash
TSCC_CANAL=Link_WiSUN_FAN TISCH_RATE_BPS=150000 MARKET_ROUND_TIMEOUT=5 ./run.sh market    # output/Co_simulacao_completa_wisun150k/
```

`50000` é o rádio da tese. `150000` e `300000` transmitem mais rápido, mas a
sensibilidade do rádio cai e a rede perde enlaces (62, 50 e 38 na IEEE 13). A
300 kbps a rede não fecha o laço do mercado, porque a ligação da subestação ao
resto do alimentador passa a depender de enlaces com PER alto, e o despacho não
chega a todos os prosumidores. A 150 kbps a negociação converge em 42 rodadas,
mas na operação o ciclo 1 perde mensagens do concentrador para alguns
prosumidores. Cada perda faz o remetente esperar o tempo limite da rodada (15 s em
relógio real) antes de retransmitir, e a execução leva bem mais que a de 50 kbps
(27 min com `MARKET_ROUND_TIMEOUT=5`, em 07/12/2026);
`MARKET_ROUND_TIMEOUT=3` encurta essa espera sem alterar o resultado.

## Canais de taxa fixa

```bash
TSCC_CANAL=RFMesh TSCC_TOPOLOGIA=estrela TSCC_SUBESTACAO=cabo \
  MARKET_ROUND_TIMEOUT=6 ./run.sh market    # output/Co_simulacao_completa_rfmesh_estrela_sub_cabo/
```

RF Mesh, PLC, 4G, 5G e cabo usam a taxa, o atraso e o PER declarados no
`Profiles.ned`, com a perda pela distância do `AgentNode`. Cada mensagem perdida
faz o remetente aguardar o tempo limite da rodada em relógio real antes de
retransmitir, e `MARKET_ROUND_TIMEOUT` encurta essa espera sem alterar o
resultado.

## Variações para isolar efeitos

| Variação | Variável | Efeito |
|---|---|---|
| subestação por cabo | `TSCC_SUBESTACAO=cabo` | o DSO, o mercado e o concentrador, que na IEEE 13 ficam na subestação, deixam de se comunicar pelo rádio |
| tamanhos de mensagem da implementação de referência | `NET_MESSAGE_SIZE=declarado` | a rede recebe as classes de tamanho fixas da tese no lugar do tamanho do conteúdo serializado |
| outra topologia de rádio | `TSCC_SEMENTE=<n>` ou `TSCC_ENLACES=<tisch_links.csv>` | sorteia outro levantamento de enlaces, ou repete um já gravado |
| tempo limite fixo por rodada | `MARKET_ROUND_TIMEOUT=<segundos>` | substitui o tempo limite calculado pelo backend |

## A pasta de saída

O nome da pasta é montado a partir da configuração, pelo console e pela linha de
comando: a rede do projeto grava em `Co_simulacao_completa`, com um sufixo para
cada variável fora do padrão, e as outras redes em `Simulacao_ideal` e
`Simulacao_com_perda_<p>pct`
([o nome da pasta](../reference/output-files.md#o-nome-da-pasta)).
