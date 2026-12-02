# Instalação

## Requisitos

- Docker e Docker Compose. Cada simulador roda no seu contêiner, e nada além
  disso é instalado no host.
- IBM CPLEX, o solver dos modelos de otimização. A licença acadêmica é pessoal
  (gratuita pelo IBM Academic Initiative), e por isso ele não está no
  repositório nem nas imagens e é montado do host em tempo de execução.
- Python 3.12 e [uv](https://github.com/astral-sh/uv), só para o ambiente local
  opcional (ver abaixo) e para esta documentação.

## Obter e construir

```bash
git clone --recurse-submodules https://github.com/grei-ufc/co-simulation-opentes
cd co-simulation-opentes
docker compose build        # uma vez, ou depois de mudar um Dockerfile
```

O `--recurse-submodules` baixa o código dos times, que fica em `teams/` (ver
[Organização dos repositórios](../explanation/repositories.md)). Num clone feito
sem ele, rode `git submodule update --init`, e o `run.sh` avisa se algum
submódulo estiver vazio.

O primeiro `build` compila o OMNeT++ e leva alguns minutos. São construídas
cinco imagens, cada uma pelo Dockerfile de um time, `opentes/omnet` e
`opentes/comunicacao` (TSCC), `opentes/grid` (TSRE, serve também ao coletor),
`opentes/pade` (TTESO) e `opentes/mosaik` (o cenário, que serve também às
figuras). Os serviços estão em [Serviços Docker](../reference/docker-services.md).

## Apontar o CPLEX

```bash
export CPLEX_HOME=$HOME/IBM/CPLEX_Studio2211/cplex
```

O `run.sh` confere se `$CPLEX_HOME/bin/x86-64_linux/cplex` existe antes de
qualquer comando que otimize, e interrompe a execução com uma mensagem se não
existir. O console guarda esse caminho na configuração, e por isso basta
informá-lo uma vez.

## O comando `opentes` (opcional)

Um link simbólico permite chamar a plataforma de qualquer pasta.

```bash
ln -s "$PWD/run.sh" ~/.local/bin/opentes
```

Depois disso, `opentes` abre o console e `opentes market` roda a co-simulação.
O `run.sh` segue o link e sempre trabalha na pasta do repositório.

## Conferir

```bash
./run.sh
```

Sem argumentos, num terminal, o `run.sh` abre o console, que mostra o estado do
ambiente (Docker, imagens, CPLEX, matrizes do caso). Se tudo estiver marcado
como pronto, siga para a [Primeira Simulação](first-simulation.md).

## Ambiente Python local (opcional)

```bash
uv sync
```

O comando cria um `.venv` com o PADE e o grid como dependências editáveis, útil
para o autocompletar da IDE e para rodar scripts fora dos contêineres. A
co-simulação em si roda nos contêineres, porque o OMNeT++ é C++ e o OpenDSS da
imagem é o caminho testado.
