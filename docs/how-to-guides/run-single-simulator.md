# Rodar um simulador sozinho

O `run.sh` sobe os contêineres juntos e na ordem necessária. Para testar ou
estudar uma parte, cada uma também pode ser executada isolada.

## O mercado, sem agentes nem Mosaik

```bash
./run.sh centralizado
```

O comando executa a decomposição dual num laço único, na imagem `opentes/pade`. Fora do Docker, o
mesmo pacote está no
[tteso-market-opentes](https://grei-ufc.github.io/tteso-market-opentes/), com o
caso embutido.

## Os agentes, sem Mosaik

A negociação entre os agentes PADE, sem OpenDSS nem OMNeT++, está no
[tteso-agents-opentes](https://grei-ufc.github.io/tteso-agents-opentes/)
(`agentes/negociacao_isolada.py`).

## Um exemplo do PADE

A imagem `opentes/pade` traz o PADE 3.0 (o pacote `pade-agents` do PyPI) com os
exemplos do próprio pacote.

```bash
docker compose build pade
docker run --rm -w /usr/local/lib/python3.12/site-packages/pade/tests/agent_example_4 opentes/pade:local \
  pade start-runtime --username pade_user --password 12345 --port 24000 agent_example_4_updated.py
```

O `start-runtime` sobe o AMS, o Sniffer e o script dos agentes, e grava a sessão
em `logs/`. As versões comentadas dos exemplos, com o registro da migração para
o PADE 3.0, estão na branch `main` do
[tteso-agents-opentes](https://github.com/grei-ufc/tteso-agents-opentes)
(`exemplos/`).

## O OMNeT++

```bash
docker compose up omnet     # a primeira vez compila e leva alguns minutos
```

O OMNeT++ escreve `[TSCC] pronto` no log quando passa a aceitar consultas, na
porta 5556, e fica aguardando. Fora do laço do Mosaik, ele responde a qualquer cliente
ZeroMQ no contrato de `teams/tscc-com-opentes/docs/INTEGRACAO_OPENTES.md`.

## O grid

O caso e as matrizes rodam pela imagem do grid, como em
[Regenerar o caso](regenerate-case.md#passo-a-passo-pela-imagem-do-grid). O
simulador em si (`simulators.opendss.api_opendss --remote`, do TSRE) só funciona
conectado ao Mosaik, e aceita uma única conexão.
