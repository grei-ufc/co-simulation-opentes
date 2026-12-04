"""Organiza uma pasta de resultados no formato que o TSDQ le na ARGOS.

O run.sh chama este script ao fim de `market`, `centralizado` e `figuras`, e o
comando `exportar` o chama sozinho. Roda na imagem do OpenDSS (opentes/grid),
porque a topologia sai do adaptador do TSRE (`grafo_tsdq`):

    python exportar_tsdq.py /app/output/<pasta>

Le os arquivos que os simuladores gravam em <pasta>/bruto/ e escreve:

    eletrico/     result_<tag>.csv no formato da ARGOS e topologia_<tag>.json,
                  vinculada ao CSV pelo SHA-256
    comunicacao/  results_comunicacao.csv (Tempo, Origem, Atributo, Valor),
                  msg_trace.csv e tscc_links.csv, quando a rede foi o OMNeT++
    mercado/      dlmp.csv, transactions.csv, flexibility.csv, market_series.csv
    LEIA-ME.md    o que e cada arquivo, com a configuracao desta execucao

O que ainda nao existe (por exemplo, a pasta so com o `centralizado`) fica de
fora, e o script pode ser rodado de novo quando os outros arquivos chegarem.
"""
import collections
import csv
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CASO = Path("/app/data/13Bus")
TAGS = ("baseline", "negociado")
ARQ_MERCADO = ("dlmp.csv", "transactions.csv", "flexibility.csv", "market_series.csv")

FIGURAS = {
    "tensao_sem_armazenamento": "tensão de cada barra (ou fase) ao longo do dia, sem armazenamento",
    "demanda_sem_armazenamento": "demanda líquida de cada barra, sem armazenamento",
    "preco_sombra": "preço sombra por barra (ou por fase) e intervalo",
    "armazenamento_rede": "despacho do armazenamento de rede",
    "tensao_negociada": "tensão com a programação negociada",
    "demanda_negociada": "demanda com a programação negociada",
    "tensao_dois_horarios": "tensão de cada barra em dois horários, com e sem armazenamento",
    "composicao_no": "carga, armazenamento e tensão de uma barra",
    "negociacao_no": "demanda líquida de uma barra como o concentrador e o DSO a calculam a cada rodada",
    "convergencia": "demanda programada pelo concentrador e pelo DSO numa barra e horário, rodada a rodada",
    "tensao_operacao": "tensão na co-simulação, a cada 15 min",
    "demanda_operacao": "demanda na co-simulação, a cada 15 min",
    "mercados_por_no": "energia nos mercados bilateral e spot por barra",
    "precos_mercados": "preços dos mercados bilateral e spot",
    "mensagens": "tamanho e tempo de recepção das mensagens",
    "mensagens_distribuicao": "distribuição do tempo de recepção das mensagens",
    "per_distancia": "PER contra a distância entre os nós de rádio",
}

CANAIS = {
    "Link_6TiSCH_TSCH": "6TiSCH com TSCH",
    "Link_WiSUN_FAN": "Wi-SUN FAN",
    "RFMesh": "RF Mesh",
    "PLC": "PLC",
    "Link_4G": "4G",
    "Link_5G": "5G",
    "Link_Wired": "cabo",
}


def ler_config(bruto):
    cfg = {}
    arq = bruto / "configuracao.env"
    if arq.exists():
        for ln in arq.read_text().splitlines():
            if "=" in ln and not ln.startswith("#"):
                k, v = ln.split("=", 1)
                cfg[k] = v
    return cfg


# --- eletrico ---------------------------------------------------------------
def taps_aplicados(cfg, n):
    """Derivacoes dos reguladores: as da previsao, ou 0 com MARKET_REGULADOR=neutro."""
    nome = "sensitivity_fase.npz" if cfg.get("MARKET_FASE", "1") == "1" else "sensitivity_day.npz"
    z = np.load(CASO / nome)
    regs = [str(x) for x in z["reguladores"]]
    taps = np.asarray(z["taps"]).astype(int)
    if cfg.get("MARKET_REGULADOR", "previsao") == "neutro":
        taps = np.zeros_like(taps)
    if len(taps) != n:
        raise SystemExit(f"{n} linhas no resultado, {len(taps)} intervalos de derivacao")
    return regs, taps


def exportar_eletrico(bruto, saida, cfg):
    feitos = [t for t in TAGS if (bruto / f"result_{t}.csv").exists()]
    if not feitos:
        return []
    (saida / "eletrico").mkdir(exist_ok=True)
    from simulators.opendss.opendss_wrapper import OpenDSS
    w = OpenDSS(topofile=str(CASO / "Master.dss"), time_step=dt.timedelta(seconds=900),
                start_time=dt.datetime(2026, 1, 1))
    w.load_buscoords(CASO / "IEEE13Node_BusXY.csv")
    for tag in feitos:
        df = pd.read_csv(bruto / f"result_{tag}.csv")
        nomes = {}
        for c in df.columns:
            m = re.fullmatch(r"PadeMarket-0\.node_(\w+)-P_kw", c)
            if m:
                nomes[c] = f"DSS-0.Load-Load_{m[1]}-P_kw"
            m = re.fullmatch(r"PadeMarket-0\.port_(\w+)-P_kw", c)
            if m:
                nomes[c] = f"DSS-0.Load-Port_{m[1]}-P_kw"
        df = df.rename(columns=nomes)
        regs, taps = taps_aplicados(cfg, len(df))
        for i, r in enumerate(regs):
            df[f"DSS-0.RegControl-{r}-tap"] = taps[:, i]
        csv_out = saida / "eletrico" / f"result_{tag}.csv"
        df.to_csv(csv_out, index=False, na_rep="NaN")
        # A topologia e a mesma nos dois casos; o vinculo e com o CSV de cada um.
        js_out = saida / "eletrico" / f"topologia_{tag}.json"
        w.grafo_tsdq(js_out)
        topo = json.loads(js_out.read_text(encoding="utf-8"))
        topo.update(results_file=csv_out.name,
                    results_sha256=hashlib.sha256(csv_out.read_bytes()).hexdigest().upper(),
                    hash_algorithm="sha256",
                    hash_generated_at=dt.datetime.now(dt.timezone.utc).isoformat())
        js_out.write_text(json.dumps(topo, indent=4, ensure_ascii=False), encoding="utf-8")
    return feitos


# --- comunicacao --------------------------------------------------------------
def exportar_comunicacao(bruto, saida):
    trace = bruto / "msg_trace.csv"
    if not trace.exists():
        return None
    (saida / "comunicacao").mkdir(exist_ok=True)
    tr = list(csv.DictReader(open(trace)))
    por = collections.defaultdict(lambda: collections.defaultdict(list))
    env, rec, dro = (collections.Counter() for _ in range(3))
    ultimo = {}
    nos = sorted({x["sender"] for x in tr} | {x["receiver"] for x in tr})
    for x in tr:
        # A negociacao do dia seguinte acontece antes do primeiro passo: Tempo 0.
        por[int(x["t"]) if x["t"] else 0][x["receiver"]].append(x)
    linhas = []
    for t in range(96):
        for x in [m for n in nos for m in por[t][n]]:
            env[x["sender"]] += 1
        for n in nos:
            ok, lat, tam, jit, msg = 0, [], [], [], []
            for x in por[t][n]:
                if x["dropped"] == "1":
                    dro[n] += 1
                    continue
                ok += 1
                d = float(x["delay_s"])
                p = ultimo.get((x["sender"], n))
                jit.append(f"{abs(d - p) if p is not None else 0.0:.6f}")
                ultimo[(x["sender"], n)] = d
                lat.append(f"{d:.6f}")
                tam.append(x["bytes"])
                msg.append(json.dumps({"performative": x["performative"],
                                       "sender": x["sender"] + "@opentes",
                                       "receivers": [n + "@opentes"], "ciclo": x["ciclo"]}))
            rec[n] += ok
            o = f"OmnetSim-0.{n}"
            linhas += [(t, o, "status", "active"), (t, o, "packets_sent", env[n]),
                       (t, o, "packets_received", rec[n]), (t, o, "packets_dropped", dro[n]),
                       (t, o, "val_out", "|||".join(msg)), (t, o, "packet_sizes_out", "|||".join(tam)),
                       (t, o, "latencies_out", "|||".join(lat)), (t, o, "jitters_out", "|||".join(jit))]
    with open(saida / "comunicacao" / "results_comunicacao.csv", "w", newline="") as f:
        e = csv.writer(f)
        e.writerow(["Tempo", "Origem", "Atributo", "Valor"])
        e.writerows(linhas)
    shutil.copy(trace, saida / "comunicacao" / "msg_trace.csv")
    if (bruto / "tscc_links.csv").exists():
        shutil.copy(bruto / "tscc_links.csv", saida / "comunicacao" / "tscc_links.csv")
    perdidas = sum(1 for x in tr if x["dropped"] == "1")
    return {"agentes": len(nos), "mensagens": len(tr), "perdidas": perdidas}


# --- mercado ------------------------------------------------------------------
def exportar_mercado(bruto, saida):
    achados = [a for a in ARQ_MERCADO if (bruto / a).exists()]
    if achados:
        (saida / "mercado").mkdir(exist_ok=True)
        for a in achados:
            shutil.copy(bruto / a, saida / "mercado" / a)
    return achados


# --- LEIA-ME ----------------------------------------------------------------
def descrever_config(cfg):
    g = cfg.get
    rede = g("NET_BACKEND", "omnet")
    linhas = []
    if rede == "omnet":
        canais = [CANAIS.get(c, c) for c in g("TSCC_CANAL", "Link_6TiSCH_TSCH").split(",")]
        txt = ", ".join(canais)
        if "Link_WiSUN_FAN" in g("TSCC_CANAL", ""):
            txt += f" a {int(g('TISCH_RATE_BPS', '50000')) // 1000} kbps"
        if "Link_6TiSCH_TSCH" in g("TSCC_CANAL", "Link_6TiSCH_TSCH"):
            txt += f", {g('TISCH_CELLS', '2')} *cells* por enlace"
        linhas += [("Rede entre os agentes", "OMNeT++ (TSCC) no laço do Mosaik"),
                   ("Canal", txt),
                   ("Topologia", g("TSCC_TOPOLOGIA", "malha")),
                   ("Subestação", "pelo rádio" if g("TSCC_SUBESTACAO", "radio") == "radio" else "por cabo")]
    elif rede == "ideal":
        linhas.append(("Rede entre os agentes", "entrega ideal, sem simulador de rede"))
    else:
        p = float(g("NET_DROP_PROBABILITY", "0")) * 100
        linhas.append(("Rede entre os agentes", f"canal com perda sorteada de {p:g}%, sem simulador de rede"))
    fase = g("MARKET_FASE", "1") == "1"
    linhas.append(("Análise", "por fase" if fase else "por barra"))
    if fase:
        linhas.append(("Inversor do armazenamento",
                       "quatro fios (fases independentes)" if g("MARKET_DISPOSITIVO", "independente") == "independente"
                       else "três fios (fases equilibradas)"))
    linhas.append(("Regulador", "derivações pela previsão" if g("MARKET_REGULADOR", "previsao") == "previsao"
                   else "neutro (derivação 0)"))
    if g("MARKET_CRITERIO", "relativo") == "relativo":
        linhas.append(("Critério de parada", f"relativo, desacordo de até {g('MARKET_EPS_REL', '1e-3')} da potência do dispositivo"))
    else:
        linhas.append(("Critério de parada", f"absoluto, desacordo de até {g('MARKET_EPS', '1e-3')} kW"))
    linhas.append(("Cenários por prosumidor", g("MARKET_SCENARIOS", "1")))
    return linhas


def outras_variaveis(cfg):
    """Variaveis fora do padrao que a tabela de configuracao nao mostra."""
    padrao = {"MARKET_ALPHA": "0.6", "MARKET_STORAGE_PF": "none", "MARKET_V_BACKOFF": "1e-3",
              "MARKET_V_ACAO_MIN": "0.971", "MARKET_V_ACAO_MAX": "1.03", "MARKET_REALIZED": "1",
              "MARKET_REALIZED_MODE": "perturb", "MARKET_REALIZED_SPREAD": "0.10",
              "MARKET_REALIZED_DAY": "9", "MARKET_MAX_ROUNDS": "150", "NET_MESSAGE_SIZE": "real",
              "TSCC_SEMENTE": "0", "TSCC_ENLACES": ""}
    fora = []
    for k, v in padrao.items():
        atual = cfg.get(k, v)
        try:
            igual = float(atual) == float(v)
        except ValueError:
            igual = atual == v
        if not igual:
            fora.append(f"`{k}={atual}`")
    return fora


def resumo_execucao(bruto, com):
    itens = []
    run = bruto / "run.json"
    if run.exists():
        r = json.loads(run.read_text())
        itens.append(f"Negociação distribuída: {r['rounds']} rodadas, "
                     + ("convergiu" if r["converged"] else "não convergiu")
                     + f", {r.get('retransmissions', 0)} retransmissões.")
    elif (bruto / "history.json").exists():
        h = json.loads((bruto / "history.json").read_text())
        itens.append(f"Negociação centralizada: {len(h)} rodadas (a co-simulação ainda não rodou nesta pasta).")
    if com:
        itens.append(f"Comunicação: {com['mensagens']} mensagens entre {com['agentes']} agentes, "
                     f"{com['perdidas']} perdidas.")
    return itens


def escrever_leiame(pasta, bruto, cfg, eletrico, com, mercado):
    # A data vem do host (OPENTES_DATA), porque o conteiner roda em UTC.
    hoje = os.environ.get("OPENTES_DATA") or dt.date.today().strftime("%d/%m/%Y")
    L = [f"# {pasta.name}", "",
         f"Um dia (96 intervalos de 15 min) do mercado transativo no caso IEEE 13 barras, "
         f"gerado pelo co-simulation-opentes em {hoje}.", "",
         "## Configuração", "", "| Item | Valor |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in descrever_config(cfg)]
    fora = outras_variaveis(cfg)
    if fora:
        L += ["", "Outras variáveis fora do padrão: " + ", ".join(fora) + "."]
    res = resumo_execucao(bruto, com)
    if res:
        L += ["", "## Resultado", ""] + [f"- {x}" for x in res]

    L += ["", "## Pastas", "", "| Pasta | Conteúdo |", "|---|---|"]
    if eletrico:
        L.append("| `eletrico/` | tensões, potências e derivações a cada 15 min "
                 f"({' e '.join(f'`result_{t}.csv`' for t in eletrico)}) e a topologia de cada um "
                 "(`topologia_<caso>.json`) |")
    if com:
        L.append("| `comunicacao/` | `results_comunicacao.csv`, no formato da página Comunicação da ARGOS; "
                 "`msg_trace.csv`, uma linha por mensagem; `tscc_links.csv`, os enlaces da rede simulada |")
    if mercado:
        L.append(f"| `mercado/` | {', '.join(f'`{a}`' for a in mercado)} |")
    figs = sorted((pasta / "figuras").glob("*.png")) if (pasta / "figuras").is_dir() else []
    if figs:
        L.append(f"| `figuras/` | {len(figs)} figuras, listadas abaixo |")
    L.append("| `bruto/` | os arquivos como os simuladores gravam, que o `run.sh` usa para "
             "refazer as figuras e esta exportação |")
    if not com and cfg.get("NET_BACKEND", "omnet") != "omnet":
        L += ["", "Não há `comunicacao/`, porque esta execução não usou simulador de rede."]

    if eletrico:
        L += ["", "## O que é cada caso", "",
              "- `baseline`: a programação dos prosumidores, sem o mecanismo de mercado.",
              "- `negociado`: com a negociação e a fase de operação."]
        L += ["", "## Como abrir na ARGOS", "", "| Página | Arquivo |", "|---|---|",
              "| Análise Elétrica | `eletrico/result_negociado.csv` ou `eletrico/result_baseline.csv` |",
              "| Mapa de Rede | `eletrico/topologia_negociado.json` + `eletrico/result_negociado.csv`, "
              "ou o par `baseline` |"]
        if com:
            L.append("| Comunicação | `comunicacao/results_comunicacao.csv` |")
        L += ["", "Cada JSON está vinculado ao seu CSV pelo SHA-256 (`results_sha256`). "
              "Editar o CSV invalida o vínculo; `./run.sh exportar` refaz os dois."]

    L += ["", "## Convenções", ""]
    if eletrico:
        L += ["- **Tensão** (`DSS-0.Bus-<barra>-V<fase>_pu`): `NaN` na fase que a barra não tem.",
              "- **Potência** (`DSS-0.Load-...-P_kw`), em kW, positiva quando consome:",
              "  - `Load_<barra>`: demanda líquida da barra (carga menos fotovoltaico), "
              "negativa quando a barra exporta.",
              "  - `Port_<barra>_<fase>`: armazenamento naquela fase, positivo carregando "
              "e negativo descarregando. Só existe na análise por fase.",
              "- **Derivação** (`DSS-0.RegControl-reg<n>-tap`): a posição aplicada em cada intervalo, "
              "de -16 a 16."]
    if com:
        L += ["- **Comunicação**: `Tempo` é o índice do intervalo (0 a 95). A negociação do dia "
              "seguinte acontece antes do primeiro passo e aparece toda em `Tempo` 0. Latência em "
              "segundos, tamanho em bytes, contadores acumulados. O campo `val_out` traz remetente, "
              "destinatário, performativa e ciclo, sem o conteúdo da mensagem."]
    if mercado:
        L += ["- **Mercado**: preço locacional por porta e intervalo (`dlmp.csv`), energia e custo "
              "nos mercados bilateral e spot (`transactions.csv`, por dia, e `market_series.csv`, por "
              "intervalo) e quanto cada porta deslocou (`flexibility.csv`). As colunas `_signal` "
              "estão em unidade de preço sombra, sem calibração monetária."]

    if figs:
        L += ["", "## Figuras", "", "| Arquivo | Conteúdo |", "|---|---|"]
        for f in figs:
            base = re.sub(r"_\d+$", "", f.stem)
            desc = FIGURAS.get(base, "")
            if base != f.stem:
                desc += f" (barra {f.stem.rsplit('_', 1)[1]})"
            L.append(f"| `{f.name}` | {desc} |")

    if eletrico:
        L += ["", "## Observações para o TSDQ", "",
              "Na versão `13a7f76` da ARGOS, as colunas `P_kw` de carga e armazenamento aparecem "
              "como \"Potência do Gerador (MW)\", embora estejam em kW e ligadas ao equipamento "
              "certo, e na página Comunicação os agentes do mercado aparecem como \"Rede\", porque "
              "a classificação reconhece só `AgenteCentral` e `AgenteP_*`."]
    (pasta / "LEIA-ME.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    pasta = Path(sys.argv[1])
    bruto = pasta / "bruto"
    if not bruto.is_dir() or not any(bruto.iterdir()):
        raise SystemExit(f"{bruto} vazio: rode antes 'market' ou 'centralizado'")
    cfg = ler_config(bruto)
    eletrico = exportar_eletrico(bruto, pasta, cfg)
    com = exportar_comunicacao(bruto, pasta)
    mercado = exportar_mercado(bruto, pasta)
    escrever_leiame(pasta, bruto, cfg, eletrico, com, mercado)
    print(f"exportado: eletrico {eletrico or '-'}, comunicacao "
          f"{'%d mensagens' % com['mensagens'] if com else '-'}, mercado {len(mercado)} arquivos")


if __name__ == "__main__":
    main()
