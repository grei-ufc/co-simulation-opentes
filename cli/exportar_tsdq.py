"""Exporta uma execucao da co-simulacao no contrato de entrada da ARGOS (TSDQ).

Le os arquivos que os simuladores gravam em output/.execucao/<pasta>/ e monta
a pasta de resultados output/<pasta>/:

    eletrico/     result_<cenario>.csv e topologia_<cenario>.json, vinculados
                  pelo SHA-256 dos bytes finais do CSV
    comunicacao/  results_comunicacao.csv (Tempo em segundos), msg_trace.csv,
                  tscc_links.csv e, quando ha cadastro, config.json, links.json
                  e posicoes.json; so quando a rede foi o OMNeT++
    mercado/      market_series.csv, transactions.csv, dlmp.csv, flexibility.csv
    metadados.json, LEIA-ME.md e dicionario_de_dados.md

e, com --compactar, o .zip dessa pasta em output/compactados/<pasta>.zip. Os
arquivos da execucao ficam fora da pasta de resultados porque a ARGOS rejeita
os nomes que reconhece fora de mercado/ e eletrico/.

A exportacao nao cria dado: o que o simulador nao registrou fica ausente e e
declarado nos metadados. As colunas sao associadas a topologia pelo nome, nunca
pela posicao, e uma coluna sem elemento correspondente interrompe a exportacao.

Uso (na imagem opentes/grid, porque a topologia sai do adaptador OpenDSS do TSRE):
    python exportar_tsdq.py <pacote> <bruto> --caso <pasta do caso> [--compactar <pasta>]

As funcoes abaixo de `topologia_opendss` usam so a biblioteca padrao, e os testes
podem ser chamadas com topologias sinteticas.
"""
import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import os
import re
import shutil
import zipfile
from pathlib import Path

CENARIOS = ("baseline", "negociado")
ARQ_MERCADO = ("market_series.csv", "transactions.csv", "dlmp.csv", "flexibility.csv")
COLUNAS_MERCADO = {
    "market_series.csv": ["node", "t", "bilateral_kw", "spot_kw", "spot_eur_mwh", "bilateral_eur_mwh"],
    "transactions.csv": ["node", "market", "energy_kwh", "price_eur_mwh", "cost_eur"],
    "dlmp.csv": ["node", "t", "spot_eur_mwh"],
    "flexibility.csv": ["node", "energy_shifted_kwh", "net_shift_kwh"],
}
VARIANTES = {
    "dlmp.csv": (["dlmp_signal", "adder_signal"], ["dlmp_eur_mwh", "adder_eur_mwh"]),
    "flexibility.csv": (["value_signal", "dlmp_mean_signal", "dlmp_max_signal"],
                        ["value_eur", "dlmp_mean_eur", "dlmp_max_eur"]),
}
TIPOS_EQUIPAMENTO = {"Vsource", "Load", "Capacitor", "PVSystem", "Storage", "Generator"}
TIPOS_RAMO = {"Line", "Switch", "Transformer"}
# Limites do leitor de pacotes da ARGOS (utils/mercado_zip.py).
MAX_COMPACTADO = 200 * 1024 * 1024
MAX_EXPANDIDO = 256 * 1024 * 1024
MAX_ARQUIVO = 128 * 1024 * 1024
MAX_ENTRADAS = 512
FORMATO_DATA = "%Y-%m-%d %H:%M:%S"
CANAIS = {"Link_6TiSCH_TSCH": "6TiSCH com TSCH", "Link_WiSUN_FAN": "Wi-SUN FAN",
          "RFMesh": "RF Mesh", "PLC": "PLC", "Link_4G": "4G", "Link_5G": "5G",
          "Link_Wired": "cabo"}


class ErroExportacao(Exception):
    """Inconsistencia que impede um pacote correto; nada e corrigido por suposicao."""


# --- leitura -----------------------------------------------------------------
def ler_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        linhas = list(csv.reader(f))
    if not linhas:
        raise ErroExportacao(f"{path}: arquivo vazio")
    return linhas[0], [r for r in linhas[1:] if r]


def escrever_csv(path, cabecalho, linhas):
    """CSV em UTF-8, separado por virgula, ponto decimal e quebra de linha LF."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(cabecalho)
    w.writerows(linhas)
    dados = buf.getvalue().encode("utf-8")
    Path(path).write_bytes(dados)
    return dados


def ler_config(bruto):
    cfg = {}
    for nome in ("configuracao.env",):
        arq = Path(bruto) / nome
        if arq.exists():
            for ln in arq.read_text(encoding="utf-8").splitlines():
                if "=" in ln and not ln.startswith("#"):
                    k, v = ln.split("=", 1)
                    cfg[k] = v
    return cfg


def numero(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


# --- topologia ---------------------------------------------------------------
def topologia_opendss(caso):
    """Topologia do circuito pelo adaptador do TSRE (grafo_tsdq), so na imagem do grid."""
    import tempfile
    from simulators.opendss.opendss_wrapper import OpenDSS
    caso = Path(caso)
    w = OpenDSS(topofile=str(caso / "Master.dss"), time_step=dt.timedelta(seconds=900),
                start_time=dt.datetime(2026, 1, 1))
    xy = caso / "IEEE13Node_BusXY.csv"
    if xy.exists():
        w.load_buscoords(xy)
    with tempfile.TemporaryDirectory() as d:
        arq = Path(d) / "topo.json"
        w.grafo_tsdq(arq)
        return json.loads(arq.read_text(encoding="utf-8"))


def validar_topologia(topo):
    """Confere o formato aceito pela ARGOS; devolve a lista de problemas."""
    erros = []
    if topo.get("version") != 2:
        erros.append("version deve ser 2")
    for chave in ("nodes", "edges", "elements"):
        if not isinstance(topo.get(chave), list):
            erros.append(f"{chave} deve ser uma lista")
    if erros:
        return erros
    barras = {}
    for n in topo["nodes"]:
        falta = [k for k in ("name", "kv_base", "nodes", "x", "y") if k not in n]
        if falta:
            erros.append(f"barra {n.get('name')}: faltam {falta}")
            continue
        if n["name"] in barras:
            erros.append(f"barra duplicada: {n['name']}")
        for c in ("x", "y"):
            if n[c] is not None and numero(n[c]) is None:
                erros.append(f"barra {n['name']}: {c} deve ser numero ou null")
        barras[n["name"]] = set(n["nodes"])
    nomes_ramo = set()
    for e in topo["edges"]:
        falta = [k for k in ("type", "name", "source", "target", "phases", "open", "regcontrols") if k not in e]
        if falta:
            erros.append(f"ramo {e.get('name')}: faltam {falta}")
            continue
        if e["type"] not in TIPOS_RAMO:
            erros.append(f"ramo {e['name']}: tipo {e['type']} nao aceito")
        if (e["type"], e["name"]) in nomes_ramo:
            erros.append(f"ramo duplicado: {e['type']}.{e['name']}")
        nomes_ramo.add((e["type"], e["name"]))
        for lado in ("source", "target"):
            if e[lado] not in barras:
                erros.append(f"ramo {e['name']}: barra {e[lado]} inexistente")
        for rc in e["regcontrols"]:
            if e["type"] != "Transformer":
                erros.append(f"RegControl {rc.get('name')} ligado a {e['type']} {e['name']}")
            if rc.get("bus") not in barras:
                erros.append(f"RegControl {rc.get('name')}: barra {rc.get('bus')} inexistente")
    nomes_eq = set()
    for el in topo["elements"]:
        falta = [k for k in ("type", "name", "bus", "nodes", "phases") if k not in el]
        if falta:
            erros.append(f"equipamento {el.get('name')}: faltam {falta}")
            continue
        if el["type"] not in TIPOS_EQUIPAMENTO:
            erros.append(f"equipamento {el['name']}: tipo {el['type']} nao aceito")
        if (el["type"], el["name"].casefold()) in nomes_eq:
            erros.append(f"equipamento duplicado: {el['type']}.{el['name']}")
        nomes_eq.add((el["type"], el["name"].casefold()))
        if el["bus"] not in barras:
            erros.append(f"equipamento {el['name']}: barra {el['bus']} inexistente")
        elif not set(el["nodes"]) <= barras[el["bus"]] | {0}:
            erros.append(f"equipamento {el['name']}: nos {el['nodes']} fora da barra {el['bus']}")
    return erros


def indice_topologia(topo):
    """Nomes exatos da topologia, para casar as colunas sem depender de maiusculas."""
    idx = {"Bus": {n["name"].casefold(): n["name"] for n in topo["nodes"]},
           "RegControl": {}}
    for e in topo["edges"]:
        idx.setdefault(e["type"], {})[e["name"].casefold()] = e["name"]
        for rc in e["regcontrols"]:
            idx["RegControl"][rc["name"].casefold()] = rc["name"]
    for el in topo["elements"]:
        idx.setdefault(el["type"], {})[el["name"].casefold()] = el["name"]
    return idx


# --- resultados eletricos ----------------------------------------------------
RE_DSS = re.compile(r"^DSS-0\.([A-Za-z]+)-(.+)-([^-]+)$")
RE_NO = re.compile(r"^PadeMarket-0\.node_(\w+)-P_kw$")
RE_PORTA = re.compile(r"^PadeMarket-0\.port_(\w+)-P_kw$")
RE_FV = re.compile(r"^(PVSimulator|InverterSim)-\d+\.(.+)-([^-]+)$")


def mapear_colunas(cabecalho, topo, vinculos_fv=None):
    """Para cada coluna bruta, a coluna exportada (ou None, se fica de fora).

    Devolve (mapa, avisos). Colunas de elementos sem cadastro na topologia
    interrompem a exportacao; colunas de paineis e inversores so entram com
    vinculo explicito a um PVSystem (vinculos_fv.json), sem casar indices.
    """
    idx = indice_topologia(topo)
    vinculos_fv = vinculos_fv or {}
    mapa, avisos, destino = {}, [], {}
    for col in cabecalho:
        novo = None
        if col == "date":
            novo = "date"
        elif (m := RE_NO.match(col)) or (m2 := RE_PORTA.match(col)):
            nome = f"load_{m[1]}" if m else f"port_{m2[1]}"
            exato = idx.get("Load", {}).get(nome.casefold())
            if exato is None:
                raise ErroExportacao(f"{col}: elemento Load {nome} nao existe na topologia")
            novo = f"DSS-0.Load-{exato}-P_kw"
        elif m := RE_DSS.match(col):
            tipo, nome, attr = m.groups()
            exato = idx.get(tipo, {}).get(nome.casefold())
            if exato is None:
                raise ErroExportacao(f"{col}: {tipo} {nome} nao existe na topologia")
            novo = f"DSS-0.{tipo}-{exato}-{attr}"
        elif m := RE_FV.match(col):
            ident = m[2]
            v = vinculos_fv.get(ident)
            if not v:
                avisos.append(f"{col}: sem vinculo explicito a um PVSystem; fica de fora")
            else:
                pv = idx.get("PVSystem", {}).get(str(v.get("pvsystem", "")).casefold())
                if pv is None:
                    raise ErroExportacao(f"{col}: vinculo aponta para PVSystem inexistente {v.get('pvsystem')}")
                novo = col
        else:
            avisos.append(f"{col}: grandeza interna da execucao, fora do contrato; fica em output/.execucao/")
        if novo is not None:
            if novo in destino:
                raise ErroExportacao(f"{col} e {destino[novo]} dariam a mesma coluna {novo}")
            destino[novo] = col
        mapa[col] = novo
    if mapa.get("date") != "date":
        raise ErroExportacao("primeira coluna temporal 'date' ausente")
    return mapa, avisos


def validar_datas(valores):
    """Datas validas, unicas e crescentes; devolve o passo em segundos."""
    try:
        ts = [dt.datetime.strptime(v, FORMATO_DATA) for v in valores]
    except ValueError as e:
        raise ErroExportacao(f"data invalida na coluna date: {e}") from e
    if len(ts) < 1:
        raise ErroExportacao("sem linhas de resultado")
    difs = {(b - a).total_seconds() for a, b in zip(ts, ts[1:])}
    if any(d <= 0 for d in difs):
        raise ErroExportacao("datas repetidas ou fora de ordem")
    if len(difs) > 1:
        raise ErroExportacao(f"passo temporal irregular: {sorted(difs)}")
    return ts, (difs.pop() if difs else None)


def converter_eletrico(cabecalho, linhas, topo, vinculos_fv=None):
    """Colunas renomeadas pela topologia, com NaN nas fases que a barra nao tem."""
    mapa, avisos = mapear_colunas(cabecalho, topo, vinculos_fv)
    if cabecalho[0] != "date":
        raise ErroExportacao("a primeira coluna deve ser date")
    nos_barra = {n["name"]: set(n["nodes"]) for n in topo["nodes"]}
    manter = [i for i, c in enumerate(cabecalho) if mapa[c] is not None]
    novo_cab = [mapa[cabecalho[i]] for i in manter]
    datas, passo = validar_datas([r[0] for r in linhas])
    fase_col = {}
    for j, c in enumerate(novo_cab):
        m = re.match(r"^DSS-0\.Bus-(.+)-V([123])_pu$", c)
        if m:
            fase_col[j] = (m[1], int(m[2]) in nos_barra[m[1]])
    saida, vazios = [], collections_counter()
    for r in linhas:
        if len(r) != len(cabecalho):
            raise ErroExportacao(f"linha com {len(r)} campos, cabecalho com {len(cabecalho)}")
        nova = []
        for j, i in enumerate(manter):
            v = r[i].strip()
            if j in fase_col:
                barra, existe = fase_col[j]
                if existe and numero(v) is None:
                    raise ErroExportacao(f"{novo_cab[j]}: fase existente sem medicao em {r[0]}")
                if not existe:
                    if numero(v) is not None:
                        raise ErroExportacao(f"{novo_cab[j]}: fase que a barra {barra} nao tem, com valor {v}")
                    v = "NaN"
            elif j > 0 and numero(v) is None:
                vazios[novo_cab[j]] += 1
                v = "NaN"
            nova.append(v)
        saida.append(nova)
    for col, n in vazios.items():
        avisos.append(f"{col}: {n} intervalos sem valor, exportados como NaN")
    return novo_cab, saida, passo, datas, avisos


def collections_counter():
    import collections
    return collections.Counter()


def vincular(topo, csv_nome, dados_csv, quando=None):
    t = dict(topo)
    t.update(results_file=csv_nome,
             results_sha256=hashlib.sha256(dados_csv).hexdigest().upper(),
             hash_algorithm="sha256",
             hash_generated_at=(quando or dt.datetime.now(dt.timezone.utc)).isoformat())
    return t


# --- comunicacao -------------------------------------------------------------
def converter_comunicacao(trace, passo_s, n_intervalos):
    """results_comunicacao.csv: uma linha por (Tempo, Origem, Atributo).

    Tempo e o inicio do intervalo em segundos (indice x passo). As mensagens da
    negociacao, que acontecem antes do primeiro passo e nao tem indice, entram
    agregadas em Tempo 0 com "fase": "negociacao" no val_out.
    """
    import collections
    por = collections.defaultdict(lambda: collections.defaultdict(list))
    nos = sorted({x["sender"] for x in trace} | {x["receiver"] for x in trace})
    tmax = -1
    for x in trace:
        t = int(x["t"]) if str(x["t"]).strip() else None
        if t is not None:
            tmax = max(tmax, t)
        por[t if t is not None else 0][x["receiver"]].append((x, t is None))
    n = max(n_intervalos or 0, tmax + 1)
    env, rec, dro = (collections.Counter() for _ in range(3))
    ultimo, linhas = {}, []
    for t in range(n):
        for no in nos:
            for x, _ in por[t][no]:
                env[x["sender"]] += 1
        for no in nos:
            ok, lat, tam, jit, msg = 0, [], [], [], []
            for x, negociacao in por[t][no]:
                if str(x["dropped"]).strip() == "1":
                    dro[no] += 1
                    continue
                ok += 1
                d = numero(x["delay_s"])
                p = ultimo.get((x["sender"], no))
                jit.append(f"{abs(d - p):.6f}" if d is not None and p is not None else "NaN")
                if d is not None:
                    ultimo[(x["sender"], no)] = d
                lat.append(f"{d:.6f}" if d is not None else "NaN")
                tam.append(x["bytes"] if numero(x["bytes"]) is not None else "NaN")
                msg.append(json.dumps({
                    "performative": x["performative"], "sender": x["sender"] + "@opentes",
                    "receivers": [no + "@opentes"], "ciclo": x["ciclo"] or None,
                    "fase": "negociacao" if negociacao else "operacao",
                    "t": None if negociacao else t}, ensure_ascii=False))
            rec[no] += ok
            o = f"OmnetSim-0.{no}"
            linhas += [(t * passo_s, o, "status", "active"), (t * passo_s, o, "packets_sent", env[no]),
                       (t * passo_s, o, "packets_received", rec[no]), (t * passo_s, o, "packets_dropped", dro[no]),
                       (t * passo_s, o, "val_out", "|||".join(msg)),
                       (t * passo_s, o, "packet_sizes_out", "|||".join(tam)),
                       (t * passo_s, o, "latencies_out", "|||".join(lat)),
                       (t * passo_s, o, "jitters_out", "|||".join(jit))]
    contagem = {"mensagens": len(trace), "agentes": len(nos),
                "entregues": sum(1 for x in trace if str(x["dropped"]).strip() != "1"),
                "descartadas": sum(1 for x in trace if str(x["dropped"]).strip() == "1"),
                "negociacao": sum(1 for x in trace if not str(x["t"]).strip()),
                "pendentes": 0}
    return linhas, contagem


def metadados_comunicacao(cfg, cadastro, enlaces, posicoes_xy, barras):
    """config.json, links.json e posicoes.json, so com dados registrados.

    O no de radio de cada agente vem do cadastro da execucao (agentes_rede.json),
    as coordenadas do nodes_xy.csv do caso e os enlaces das linhas com
    adjacent=1 do tscc_links.csv. Os enlaces so recebem tecnologia quando a
    execucao usou um unico canal de radio em malha, com a subestacao pelo radio.
    """
    if not cadastro:
        return None, None, None, ["sem agentes_rede.json: config, links e posicoes nao foram gerados"]
    avisos = []
    agentes_no = {}
    for a in cadastro:
        agentes_no.setdefault(a["no_radio"], []).append(a["agente"])
    config = {
        "topologia": f"{CANAIS.get(cfg.get('TSCC_CANAL', ''), cfg.get('TSCC_CANAL'))}, "
                     f"{cfg.get('TSCC_TOPOLOGIA', 'malha')}, subestacao pelo "
                     f"{'radio' if cfg.get('TSCC_SUBESTACAO', 'radio') == 'radio' else 'cabo'}",
        "canal": cfg.get("TSCC_CANAL"), "topologia_rede": cfg.get("TSCC_TOPOLOGIA"),
        "subestacao": cfg.get("TSCC_SUBESTACAO"), "tisch_cells": cfg.get("TISCH_CELLS"),
        "taxa_wisun_bps": cfg.get("TISCH_RATE_BPS"), "semente": cfg.get("TSCC_SEMENTE"),
        "tamanho_mensagem": cfg.get("NET_MESSAGE_SIZE"),
        "agentes": [{"id": a["agente"], "no_radio": a["no_radio"],
                     "barra": a["no_radio"] if a["no_radio"] in barras else None}
                    for a in cadastro],
    }

    def ids(no):
        return agentes_no.get(no) or [no]

    posicoes = []
    for no, (x, y) in sorted(posicoes_xy.items()):
        for i in ids(no):
            posicoes.append({"id": i, "x": x, "y": y,
                             "camada": "agente" if no in agentes_no else "no de radio sem agente"})
    sem_pos = sorted(no for no in agentes_no if no not in posicoes_xy)
    if sem_pos:
        avisos.append(f"nos de radio sem coordenada no caso: {sem_pos}")
    links = None
    canais = [c for c in str(cfg.get("TSCC_CANAL", "")).split(",") if c]
    if (len(canais) == 1 and cfg.get("TSCC_TOPOLOGIA", "malha") == "malha"
            and cfg.get("TSCC_SUBESTACAO", "radio") == "radio" and enlaces is not None):
        links = []
        for e in enlaces:
            if str(e.get("adjacent")).strip() == "1":
                for a in ids(e["name_i"]):
                    for b in ids(e["name_j"]):
                        links.append({"origem": a, "destino": b, "tipo": CANAIS.get(canais[0], canais[0])})
    else:
        avisos.append("links.json nao gerado: a tecnologia de cada enlace so e conhecida com um "
                      "unico canal de radio em malha e a subestacao pelo radio")
    return config, links, posicoes, avisos


# --- mercado -----------------------------------------------------------------
def validar_mercado(nome, cabecalho, linhas):
    erros = []
    falta = [c for c in COLUNAS_MERCADO[nome] if c not in cabecalho]
    if nome in VARIANTES:
        sinal, eur = VARIANTES[nome]
        tem_s, tem_e = any(c in cabecalho for c in sinal), any(c in cabecalho for c in eur)
        if tem_s == tem_e:
            erros.append(f"{nome}: declare uma unica variante (_signal ou monetaria)")
        else:
            falta += [c for c in (sinal if tem_s else eur) if c not in cabecalho]
    if falta:
        erros.append(f"{nome}: colunas ausentes {falta}")
    if len(set(cabecalho)) != len(cabecalho):
        erros.append(f"{nome}: cabecalhos duplicados")
    if erros:
        return erros
    ci = {c: i for i, c in enumerate(cabecalho)}
    chaves = [c for c in ("node", "fase", "market", "t") if c in ci]
    vistos = set()
    for r in linhas:
        k = tuple(r[ci[c]] for c in chaves)
        if k in vistos:
            erros.append(f"{nome}: registro duplicado {k}")
            break
        vistos.add(k)
        if "t" in ci and not re.fullmatch(r"\d+", r[ci["t"]].strip()):
            erros.append(f"{nome}: t nao inteiro nao negativo ({r[ci['t']]})")
            break
        if "fase" in ci and r[ci["fase"]].strip().upper() not in ("A", "B", "C"):
            erros.append(f"{nome}: fase {r[ci['fase']]}")
            break
    return erros


def reconciliar_mercado(series, transacoes, minutos):
    """Energia e custo das transacoes contra as series (kW x h; custo em EUR = kWh/1000 x EUR/MWh)."""
    import collections
    sc, sl = series
    tc, tl = transacoes
    si = {c: i for i, c in enumerate(sc)}
    ti = {c: i for i, c in enumerate(tc)}
    calc = collections.defaultdict(lambda: [0.0, 0.0])
    h = minutos / 60
    for r in sl:
        for mkt, p, pr in (("bilateral", "bilateral_kw", "bilateral_eur_mwh"),
                           ("spot", "spot_kw", "spot_eur_mwh")):
            kw, preco = float(r[si[p]]), float(r[si[pr]])
            calc[(r[si["node"]], mkt)][0] += kw * h
            calc[(r[si["node"]], mkt)][1] += kw * h * preco / 1000
    piores = {"energia_kwh": 0.0, "custo_eur": 0.0}
    faltando = []
    for r in tl:
        k = (r[ti["node"]], r[ti["market"]].lower())
        if k not in calc:
            faltando.append(k)
            continue
        e, c = calc[k]
        piores["energia_kwh"] = max(piores["energia_kwh"], abs(e - float(r[ti["energy_kwh"]])))
        piores["custo_eur"] = max(piores["custo_eur"], abs(c - float(r[ti["cost_eur"]])))
    return {"maior_diferenca_energia_kwh": piores["energia_kwh"],
            "maior_diferenca_custo_eur": piores["custo_eur"],
            "transacoes_sem_serie": [list(k) for k in faltando],
            "reconcilia": not faltando and piores["energia_kwh"] < 1e-3 and piores["custo_eur"] < 1e-3}


# --- pacote ------------------------------------------------------------------
def validar_pacote(pasta):
    """Confere a pasta de visualizacao; devolve a lista de problemas."""
    pasta = Path(pasta)
    erros = []
    reconhecidos = {f"result_{c}.csv" for c in CENARIOS} | {f"topologia_{c}.json" for c in CENARIOS}
    vistos = {}
    for p in pasta.rglob("*"):
        rel = p.relative_to(pasta).as_posix()
        if p.is_symlink():
            erros.append(f"{rel}: link nao permitido")
        chave = rel.casefold()
        if chave in vistos:
            erros.append(f"{rel}: caminho duplicado com {vistos[chave]}")
        vistos[chave] = rel
        if p.is_file():
            nome, pai = p.name.casefold(), p.parent.name.casefold()
            if nome in ARQ_MERCADO and pai != "mercado":
                erros.append(f"{rel}: deveria estar em mercado/")
            if nome in reconhecidos and pai != "eletrico":
                erros.append(f"{rel}: deveria estar em eletrico/")
            if nome.endswith(".env"):
                erros.append(f"{rel}: arquivo .env no pacote")
            if p.stat().st_size > MAX_ARQUIVO:
                erros.append(f"{rel}: excede 128 MiB")
    for c in CENARIOS:
        csv_p, js_p = pasta / "eletrico" / f"result_{c}.csv", pasta / "eletrico" / f"topologia_{c}.json"
        if csv_p.exists() != js_p.exists():
            erros.append(f"{c}: par CSV/JSON incompleto")
            continue
        if not csv_p.exists():
            continue
        topo = json.loads(js_p.read_text(encoding="utf-8"))
        erros += [f"{c}: {e}" for e in validar_topologia(topo)]
        if topo.get("results_sha256") != hashlib.sha256(csv_p.read_bytes()).hexdigest().upper():
            erros.append(f"{c}: SHA-256 nao confere com o CSV")
        if topo.get("results_file") != csv_p.name:
            erros.append(f"{c}: results_file aponta para {topo.get('results_file')}")
        cab, linhas = ler_csv(csv_p)
        if len(set(cab)) != len(cab):
            erros.append(f"{c}: cabecalhos duplicados")
        try:
            mapear_colunas(cab, topo)
            validar_datas([r[0] for r in linhas])
        except ErroExportacao as e:
            erros.append(f"{c}: {e}")
        nos = {n["name"]: set(n["nodes"]) for n in topo["nodes"]}
        for j, col in enumerate(cab):
            m = re.match(r"^DSS-0\.Bus-(.+)-V([123])_pu$", col)
            if m:
                existe = int(m[2]) in nos.get(m[1], set())
                vals = [numero(r[j]) for r in linhas]
                if existe and any(v is None for v in vals):
                    erros.append(f"{c}: {col} com fase existente sem medicao")
                if not existe and any(v is not None for v in vals):
                    erros.append(f"{c}: {col} com valor numa fase que a barra nao tem")
                if existe and any(v is not None and not 0.3 < v < 2.0 for v in vals):
                    erros.append(f"{c}: {col} fora da faixa plausivel em pu")
    for nome in ARQ_MERCADO:
        p = pasta / "mercado" / nome
        if p.exists():
            cab, linhas = ler_csv(p)
            erros += validar_mercado(nome, cab, linhas)
    rc = pasta / "comunicacao" / "results_comunicacao.csv"
    if rc.exists():
        cab, linhas = ler_csv(rc)
        if cab != ["Tempo", "Origem", "Atributo", "Valor"]:
            erros.append("comunicacao: cabecalho diferente de Tempo,Origem,Atributo,Valor")
        chaves = [(r[0], r[1], r[2]) for r in linhas]
        if len(set(chaves)) != len(chaves):
            erros.append("comunicacao: Tempo, Origem e Atributo duplicados")
        if any(numero(r[0]) is None or float(r[0]) < 0 for r in linhas):
            erros.append("comunicacao: Tempo deve ser segundos nao negativos")
        listas = {}
        for r in linhas:
            if r[2] in ("val_out", "packet_sizes_out", "latencies_out", "jitters_out"):
                listas.setdefault((r[0], r[1]), {})[r[2]] = [] if not r[3] else r[3].split("|||")
        for k, d in listas.items():
            if len({len(v) for v in d.values()}) > 1:
                erros.append(f"comunicacao: listas de tamanhos diferentes em {k}")
                break
        tr = pasta / "comunicacao" / "msg_trace.csv"
        if tr.exists():
            tc, tl = ler_csv(tr)
            ti = {c: i for i, c in enumerate(tc)}
            entregues = sum(1 for r in tl if r[ti["dropped"]] != "1")
            descartadas = len(tl) - entregues
            ultimos = {}
            for r in linhas:
                if r[2] in ("packets_sent", "packets_received", "packets_dropped"):
                    ultimos[(r[1], r[2])] = int(r[3])
            soma = {a: sum(v for (o, at), v in ultimos.items() if at == a)
                    for a in ("packets_sent", "packets_received", "packets_dropped")}
            if soma["packets_received"] != entregues or soma["packets_dropped"] != descartadas:
                erros.append(f"comunicacao: contadores {soma} nao reconciliam com o traco "
                             f"({entregues} entregues, {descartadas} descartadas)")
            if soma["packets_sent"] != len(tl):
                erros.append("comunicacao: packets_sent diferente do numero de mensagens do traco")
            n_msgs = sum(len(d.get("val_out", [])) for d in listas.values())
            if n_msgs != entregues:
                erros.append(f"comunicacao: {n_msgs} mensagens em val_out, {entregues} entregues no traco")
    return erros


def empacotar(pasta, destino, raiz):
    """Zip com uma unica pasta externa, caminhos relativos e os limites da ARGOS."""
    pasta, destino = Path(pasta), Path(destino)
    arquivos = sorted(p for p in pasta.rglob("*") if p.is_file() and not p.name.endswith(".env"))
    if len(arquivos) > MAX_ENTRADAS:
        raise ErroExportacao(f"{destino.name}: {len(arquivos)} entradas, limite {MAX_ENTRADAS}")
    total = sum(p.stat().st_size for p in arquivos)
    if total > MAX_EXPANDIDO or any(p.stat().st_size > MAX_ARQUIVO for p in arquivos):
        raise ErroExportacao(f"{destino.name}: excede os limites descompactados da ARGOS")
    destino.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for p in arquivos:
            z.write(p, f"{raiz}/{p.relative_to(pasta).as_posix()}")
    if destino.stat().st_size > MAX_COMPACTADO:
        raise ErroExportacao(f"{destino.name}: excede 200 MiB compactados")
    return len(arquivos), total


# --- documentacao ------------------------------------------------------------
def descrever_config(cfg):
    g = cfg.get
    linhas = []
    rede = g("NET_BACKEND", "omnet")
    if rede == "omnet":
        canais = [CANAIS.get(c, c) for c in g("TSCC_CANAL", "Link_6TiSCH_TSCH").split(",")]
        txt = ", ".join(canais)
        if "Link_WiSUN_FAN" in g("TSCC_CANAL", ""):
            txt += f" a {int(g('TISCH_RATE_BPS', '50000')) // 1000} kbps"
        if "Link_6TiSCH_TSCH" in g("TSCC_CANAL", "Link_6TiSCH_TSCH"):
            txt += f", {g('TISCH_CELLS', '2')} *cells* por enlace"
        linhas += [("Rede entre os agentes", "OMNeT++ (TSCC) no laço do Mosaik"), ("Canal", txt),
                   ("Topologia da rede", g("TSCC_TOPOLOGIA", "malha")),
                   ("Subestação", "pelo rádio" if g("TSCC_SUBESTACAO", "radio") == "radio" else "por cabo")]
    elif rede == "ideal":
        linhas.append(("Rede entre os agentes", "entrega ideal, sem simulador de rede"))
    else:
        linhas.append(("Rede entre os agentes",
                       f"canal com perda sorteada de {float(g('NET_DROP_PROBABILITY', '0')) * 100:g}%, sem simulador de rede"))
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


def escrever_documentacao(pasta, meta, figuras):
    """LEIA-ME.md (visão geral) e dicionario_de_dados.md (contrato de cada arquivo)."""
    m = meta
    L = [f"# {m['execucao']}", "",
         f"Resultados de uma execução do co-simulation-opentes (mercado transativo, agentes "
         f"PADE, OpenDSS e, quando indicado, OMNeT++), exportados em {m['exportado_em']} no "
         f"formato de entrada da ARGOS. O significado de cada coluna, as unidades e as "
         f"convenções estão em `dicionario_de_dados.md`; os mesmos fatos, para leitura por "
         f"programa, estão em `metadados.json`.", "",
         "## Configuração", "", "| Item | Valor |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in m["configuracao_legivel"]]
    if m.get("outras_variaveis"):
        L += ["", "Outras variáveis fora do padrão: " + ", ".join(f"`{x}`" for x in m["outras_variaveis"]) + "."]
    if m.get("resultado"):
        L += ["", "## Resultado", ""] + [f"- {x}" for x in m["resultado"]]
    L += ["", "## Conteúdo", "", "| Caminho | Conteúdo |", "|---|---|"]
    if m["arquivos"]["eletrico"]:
        L.append("| `eletrico/` | `result_<cenário>.csv` e `topologia_<cenário>.json` de cada cenário, vinculados pelo SHA-256 |")
    if m["arquivos"]["comunicacao"]:
        L.append("| `comunicacao/` | " + ", ".join(f"`{a}`" for a in m["arquivos"]["comunicacao"]) + " |")
    if m["arquivos"]["mercado"]:
        L.append("| `mercado/` | " + ", ".join(f"`{a}`" for a in m["arquivos"]["mercado"]) + " |")
    if figuras:
        L.append(f"| `figuras/` | {len(figuras)} figuras da execução, que não substituem os resultados numéricos |")
    L.append("| `metadados.json`, `dicionario_de_dados.md` | contrato documentado deste pacote |")
    L += ["", f"Os arquivos que os simuladores gravaram ficam em `output/.execucao/{m['execucao']}/` "
          "e não fazem parte desta pasta."]
    if not m["arquivos"]["comunicacao"]:
        L += ["", m["comunicacao"]["situacao"]]
    L += ["", "## Como abrir na ARGOS", "", "| Página | Arquivos |", "|---|---|"]
    if m["arquivos"]["eletrico"]:
        L += ["| Análise Elétrica | `eletrico/result_negociado.csv` ou `eletrico/result_baseline.csv` |",
              "| Mapa de Rede | `eletrico/topologia_<cenário>.json` com o `eletrico/result_<cenário>.csv` do mesmo cenário |"]
    if m["arquivos"]["comunicacao"]:
        L.append("| Comunicação | `comunicacao/results_comunicacao.csv`; opcionais: `config.json`, `links.json`, `posicoes.json` |")
    L.append("| Mercado Transativo | `output/compactados/<pasta>.zip` (criado com a opção de compactar) ou um .zip desta pasta, que contém `mercado/` e `eletrico/` |")
    L += ["", "A página Mercado Transativo lê só `mercado/` e `eletrico/` do pacote; a "
          "presença de `comunicacao/` no `.zip` não habilita a análise da comunicação "
          "nessa página, que depende de mudança na ARGOS. Editar um CSV elétrico invalida "
          "o vínculo com a topologia; `./run.sh exportar` refaz os dois."]
    if figuras:
        L += ["", "## Figuras", "", "| Arquivo | Conteúdo |", "|---|---|"]
        for f in figuras:
            base = re.sub(r"_\d+$", "", Path(f).stem)
            desc = FIGURAS.get(base, "")
            if base != Path(f).stem:
                desc += f" (barra {Path(f).stem.rsplit('_', 1)[1]})"
            L.append(f"| `{f}` | {desc} |")
    (Path(pasta) / "LEIA-ME.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    (Path(pasta) / "dicionario_de_dados.md").write_text(dicionario(m), encoding="utf-8")


FIGURAS = {
    "tensao_sem_armazenamento": "tensão de cada barra (ou fase) ao longo do dia, com a programação dos prosumidores e sem o armazenamento de rede",
    "demanda_sem_armazenamento": "demanda líquida de cada barra, sem o armazenamento de rede",
    "preco_sombra": "preço sombra por barra (ou por fase) e intervalo",
    "armazenamento_rede": "despacho do armazenamento de rede",
    "tensao_negociada": "tensão com a programação negociada",
    "demanda_negociada": "demanda com a programação negociada",
    "tensao_dois_horarios": "tensão de cada barra em dois horários",
    "composicao_no": "carga, armazenamento e tensão de uma barra",
    "negociacao_no": "demanda líquida de uma barra como o concentrador e o DSO a calculam a cada rodada",
    "convergencia": "demanda programada pelo concentrador e pelo DSO numa barra e horário, rodada a rodada",
    "tensao_operacao": "tensão na co-simulação, a cada intervalo",
    "demanda_operacao": "demanda na co-simulação, a cada intervalo",
    "mercados_por_no": "energia nos mercados bilateral e spot por barra",
    "precos_mercados": "preços dos mercados bilateral e spot",
    "mensagens": "tamanho e tempo de recepção das mensagens",
    "mensagens_distribuicao": "distribuição do tempo de recepção das mensagens",
    "per_distancia": "PER contra a distância entre os nós de rádio",
}


def dicionario(m):
    t = m["referencia_temporal"]
    el = m["eletrico"]
    eq = m["equipamentos"]
    L = [f"# Dicionário de dados: {m['execucao']}", "",
         "Este documento é o contrato dos arquivos deste pacote. Os campos de "
         "`metadados.json` repetem os mesmos fatos em forma estruturada; a ARGOS não "
         "os interpreta automaticamente.", "",
         "## Referência temporal", "",
         f"- Passo: {t['passo_s']:g} s ({t['passo_s'] / 60:g} min), {t['intervalos']} intervalos." if t.get("passo_s") else
         "- Passo: não determinado (pacote sem resultados elétricos).",
         f"- `date` nos CSV elétricos: {t['descricao_data']}",
         "- `t` nos arquivos de mercado: índice inteiro do intervalo, a partir de 0, no mesmo passo.",
         "- `Tempo` em `results_comunicacao.csv`: início do intervalo em segundos desde o começo "
         "da simulação (`t` × passo). Cada linha agrega as mensagens recebidas no intervalo; não é o "
         "horário individual de recepção.",
         "- A negociação do dia seguinte acontece antes do primeiro passo e não tem índice de "
         "intervalo. Suas mensagens aparecem agregadas em `Tempo` 0, marcadas com "
         "`\"fase\": \"negociacao\"` no `val_out`, e com `t` vazio no `msg_trace.csv`.",
         "- `wall_time` no `msg_trace.csv` é o relógio do computador (segundos desde 1970) no "
         "registro da mensagem, sem relação com o tempo simulado.", "",
         "## Cenários", "",
         "- `baseline`: a programação que cada prosumidor calcula sozinho, incluindo o despacho do "
         "próprio armazenamento, sem negociação com a distribuidora e sem a fase de operação. "
         "O armazenamento não é nulo neste cenário.",
         "- `negociado`: a programação resultante da negociação entre concentrador, distribuidora e "
         "mercado, com a fase de operação, em que a distribuidora corrige a cada intervalo o desvio "
         "entre a demanda realizada e a prevista.",
         "- Os dois cenários usam a mesma demanda realizada.", ""]
    if el["disponivel"]:
        L += ["## eletrico/result_<cenário>.csv", "",
              "CSV em UTF-8, separado por vírgula, ponto decimal, quebra de linha LF, primeira coluna "
              "`date`. Cada coluna de equipamento usa o nome exato do elemento em "
              "`topologia_<cenário>.json`.", "",
              "| Coluna | Unidade | Significado |", "|---|---|---|",
              "| `DSS-0.Bus-{barra}-V{fase}_pu` | pu | tensão fase-neutro do nó `{fase}` da barra, lida do OpenDSS no fim do intervalo, na base `kv_base` da barra. `NaN` em toda a série quando a barra não tem o nó (ver `nodes` da barra no JSON). Zero seria medição válida. |"]
        if el["fase"]:
            L.append("| `DSS-0.Load-load_{barra}-P_kw` | kW | potência ativa do elemento `Load` da barra, positiva quando consome: a demanda líquida dos consumidores da barra (carga menos a geração fotovoltaica agregada, ver abaixo), sem o armazenamento. Total do elemento, somando as fases dele. |")
            L.append("| `DSS-0.Load-port_{barra}_{fase}-P_kw` | kW | armazenamento de uma fase, representado por um elemento `Load` monofásico (`Port`). Positivo carregando (absorvendo da rede), negativo descarregando (injetando). Não é um elemento `Storage` do OpenDSS. |")
        else:
            L.append("| `DSS-0.Load-load_{barra}-P_kw` | kW | potência ativa do elemento `Load` da barra, positiva quando consome: demanda líquida (carga menos a geração fotovoltaica agregada) mais o armazenamento da barra, que na análise por barra não tem elemento próprio. |")
        if el["derivacoes"]:
            L.append("| `DSS-0.RegControl-{nome}-tap` | posição | derivação que o OpenDSS aplicou no regulador, lida do `RegControl` em cada intervalo, de -16 a 16. |")
        L += ["", "Origem das potências: os agentes impõem a potência a cada elemento `Load`, que no "
              "circuito é de potência constante (`model=1`, com `Vminpu=0.8`), e o valor registrado é o "
              "imposto, que o OpenDSS consome enquanto a tensão fica entre 0,8 e 1,2 pu. A tensão "
              "medida ficou dentro dessa faixa em todos os intervalos (conferido na exportação)."
              if el["tensao_na_faixa_model1"] else
              "Origem das potências: os agentes impõem a potência a cada elemento `Load` "
              "(`model=1`). ATENÇÃO: a tensão saiu da faixa de 0,8 a 1,2 pu em algum intervalo, e "
              "nesses intervalos o OpenDSS não consome exatamente o valor imposto.", ""]
        L += ["Grandezas que o simulador não registrou e por isso não aparecem: " +
              ", ".join(el["indisponiveis"]) + ".", ""]
        if not el["derivacoes"]:
            L += ["As derivações dos reguladores não foram registradas nesta execução (versão do "
                  "cenário anterior a 04/12/2026) e não aparecem no CSV.", ""]
        L += ["## eletrico/topologia_<cenário>.json", "",
              "Formato aceito pela ARGOS (`version` 2), gerado pelo adaptador OpenDSS do TSRE a partir "
              "do circuito da execução. A topologia é a mesma nos dois cenários; cada arquivo traz o "
              "vínculo com o CSV do próprio cenário (`results_file`, `results_sha256` em SHA-256 dos "
              "bytes finais do CSV, `hash_algorithm`, `hash_generated_at`).", "",
              "- `nodes`: barras, com `kv_base` em kV fase-neutro (a base do OpenDSS), `nodes` com os "
              "nós elétricos que existem na barra, e `x`, `y` do arquivo de coordenadas do caso, ou "
              "`null` quando a barra não consta dele.",
              "- `edges`: linhas, chaves e transformadores; `regcontrols` lista os controles de "
              "regulador associados ao transformador, com a barra monitorada.",
              "- `elements`: equipamentos com a barra e os nós em que estão ligados; `phases` é o "
              "número de fases do equipamento, que pode ser menor que o número de nós da barra.", ""]
    L += ["## Geração fotovoltaica e armazenamento", "",
          f"- Elementos `PVSystem` ativos na topologia: {eq['pvsystem']['quantidade']}.",
          f"- {eq['pvsystem']['situacao']}",
          f"- {eq['armazenamento']}", ""]
    if m["arquivos"]["mercado"]:
        L += ["## mercado/", "",
              "| Arquivo | Colunas | Significado |", "|---|---|---|",
              "| `market_series.csv` | `node`, `t`, `bilateral_kw`, `spot_kw`, `spot_eur_mwh`, `bilateral_eur_mwh` | potência contratada no mercado bilateral (só compra) e no spot (positiva comprando, negativa vendendo) em cada intervalo, com os preços em EUR/MWh |",
              "| `transactions.csv` | `node`, `market`, `energy_kwh`, `price_eur_mwh`, `cost_eur` | energia e custo no dia, por participante e mercado |",
              "| `dlmp.csv` | `node`, `fase`, `t`, `dlmp_signal`, `spot_eur_mwh`, `adder_signal` | preço locacional por porta e intervalo: `dlmp_signal` = `spot_eur_mwh` + `adder_signal` |",
              "| `flexibility.csv` | `node`, `fase`, `energy_shifted_kwh`, `net_shift_kwh`, `value_signal`, `dlmp_mean_signal`, `dlmp_max_signal` | energia deslocada por porta (soma dos módulos e saldo) e o sinal locacional médio e máximo |", "",
              "As colunas `_signal` estão em unidade do preço sombra da negociação, sem calibração "
              "monetária, e não são preços nem custos em euro. `energy_kwh` = Σ kW × passo em horas; "
              f"`cost_eur` = Σ kW × passo em horas × EUR/MWh / 1000. Reconciliação nesta exportação: "
              f"{'as transações conferem com as séries' if m['mercado'].get('reconcilia') else 'há diferenças, registradas em metadados.json'}"
              f" (maior diferença de energia {m['mercado'].get('maior_diferenca_energia_kwh', float('nan')):.2e} kWh, "
              f"de custo {m['mercado'].get('maior_diferenca_custo_eur', float('nan')):.2e} EUR).", ""]
    if m["arquivos"]["comunicacao"]:
        L += ["## comunicacao/", "",
              "`results_comunicacao.csv` (`Tempo`, `Origem`, `Atributo`, `Valor`), uma linha por "
              "combinação de `Tempo`, `Origem` e `Atributo`. `Origem` é `OmnetSim-0.<agente>`.", "",
              "| Atributo | Significado |", "|---|---|",
              "| `status` | `active` em todos os intervalos |",
              "| `packets_sent` | mensagens enviadas pelo agente até o intervalo, acumulado |",
              "| `packets_received` | mensagens entregues ao agente até o intervalo, acumulado |",
              "| `packets_dropped` | mensagens destinadas ao agente e descartadas pela rede, acumulado |",
              "| `val_out` | mensagens entregues no intervalo, em JSON, separadas por `|||`: `performative`, `sender`, `receivers`, `ciclo`, `fase` (`negociacao` ou `operacao`) e `t`; sem o conteúdo da mensagem |",
              "| `packet_sizes_out` | tamanho de cada mensagem de `val_out`, em bytes, na mesma posição |",
              "| `latencies_out` | atraso de cada mensagem na rede simulada pelo OMNeT++, em segundos |",
              "| `jitters_out` | diferença absoluta, em segundos, entre o atraso da mensagem e o da anterior do mesmo par remetente e destinatário; `NaN` na primeira mensagem de cada par |", "",
              "`packets_forwarded` não é exportado, porque a rede não registra o encaminhamento. "
              "Não há mensagens pendentes: cada mensagem do traço foi entregue ou descartada. "
              f"Totais: {m['comunicacao']['contagem']['mensagens']} mensagens, "
              f"{m['comunicacao']['contagem']['entregues']} entregues, "
              f"{m['comunicacao']['contagem']['descartadas']} descartadas, "
              f"{m['comunicacao']['contagem']['negociacao']} na negociação.", "",
              "`msg_trace.csv` é o rastreio original, uma linha por mensagem: `wall_time` (relógio do "
              "computador), `t` (índice do intervalo; vazio na negociação), `ciclo`, `sender`, "
              "`receiver`, `performative`, `bytes` (tamanho "
              f"{'real da mensagem serializada' if m['configuracao'].get('NET_MESSAGE_SIZE', 'real') == 'real' else 'declarado pelo agente'}), "
              "`delay_s` (atraso simulado, em segundos) e `dropped` (1 se a rede descartou).", "",
              "`tscc_links.csv` é o levantamento dos pares de nós de rádio feito pelo TSCC: `name_i`, "
              "`name_j`, `distance_m`, `rssi_dbm`, `per`, e `adjacent`, que vale 1 quando o par forma "
              "enlace efetivo e 0 quando o par só foi avaliado.", ""]
        if m["comunicacao"].get("metadados"):
            L += ["`config.json` traz a configuração da rede e o cadastro de cada agente "
                  "(`id`, `no_radio` e `barra`), registrado pela execução. `posicoes.json` traz as "
                  "coordenadas dos nós de rádio, em metros, do `nodes_xy.csv` do caso, com o `id` do "
                  "agente que ocupa o nó, ou o nome do nó quando ele não tem agente. `links.json`, "
                  "quando existe, traz os pares com `adjacent` = 1 do `tscc_links.csv`, com a "
                  "tecnologia do canal da execução. A `barra` de um agente só é preenchida quando o "
                  "nome do nó de rádio coincide com o de uma barra da topologia, como o TSCC posiciona "
                  "os nós; o mercado e a distribuidora ficam na subestação, sem barra.", ""]
        for a in m["comunicacao"].get("avisos", []):
            L.append(f"- {a}")
    L += ["", "## Mudanças necessárias na ARGOS", "",
          "- A página Mercado Transativo ignora `comunicacao/` no `.zip`; analisar a comunicação "
          "junto com o mercado exige integrar essa pasta à página.",
          "- A página Comunicação classifica como \"Rede\" os agentes que não se chamam "
          "`AgenteCentral` ou `AgenteP_*`; os papéis estão no cadastro de `config.json`, que a "
          "página ainda não usa para isso.",
          "- `metadados.json` e este dicionário não são lidos pela ARGOS."]
    return "\n".join(L) + "\n"


# --- orquestracao ------------------------------------------------------------
def outras_variaveis(cfg):
    padrao = {"MARKET_ALPHA": "0.6", "MARKET_STORAGE_PF": "none", "MARKET_V_BACKOFF": "1e-3",
              "MARKET_V_ACAO_MIN": "0.971", "MARKET_V_ACAO_MAX": "1.03", "MARKET_REALIZED": "1",
              "MARKET_REALIZED_MODE": "perturb", "MARKET_REALIZED_SPREAD": "0.10",
              "MARKET_REALIZED_DAY": "9", "MARKET_MAX_ROUNDS": "150", "NET_MESSAGE_SIZE": "real",
              "TSCC_SEMENTE": "0", "TSCC_ENLACES": ""}
    fora = []
    for k, v in padrao.items():
        atual = cfg.get(k, v)
        a, b = numero(atual), numero(v)
        if (a != b) if a is not None and b is not None else atual != v:
            fora.append(f"{k}={atual}")
    return fora


def situacao_fv(topo, caso):
    pvs = [e for e in (topo or {}).get("elements", []) if e["type"] == "PVSystem"]
    if pvs:
        return {"quantidade": len(pvs), "barras": sorted({e["bus"] for e in pvs}),
                "situacao": "Cada PVSystem tem nome, barra e fases na topologia; as medições "
                            "aparecem só se a execução as registrou."}
    agregado = []
    arq = Path(caso) / "pv_kw.csv" if caso else None
    if arq and arq.exists():
        cab, linhas = ler_csv(arq)
        agregado = [c for j, c in enumerate(cab) if any((numero(r[j]) or 0) > 0 for r in linhas)]
    if agregado:
        txt = ("Não há elemento PVSystem ativo no circuito. A geração fotovoltaica dos prosumidores "
               f"das barras {', '.join(agregado)} está agregada à demanda líquida dos elementos "
               "`Load_<barra>` (perfil `pv_kw.csv` do caso), e não é possível separá-la a partir dos "
               "resultados. Não existe medição própria de geração, e a potência negativa de uma carga "
               "não deve ser lida como geração fotovoltaica.")
    else:
        txt = "Não há elemento PVSystem ativo no circuito nem geração fotovoltaica declarada no caso."
    return {"quantidade": 0, "barras": [], "geracao_agregada_na_demanda": agregado, "situacao": txt}


def exportar(pacote, bruto, topologia, caso=None, compactados=None, data=None):
    pacote, bruto = Path(pacote), Path(bruto)
    if not bruto.is_dir() or not any(bruto.iterdir()):
        raise ErroExportacao(f"{bruto} vazio: rode antes 'market' ou 'centralizado'")
    cfg = ler_config(bruto)
    for sub in ("eletrico", "comunicacao", "mercado"):
        shutil.rmtree(pacote / sub, ignore_errors=True)
    for arq in ("LEIA-ME.md", "dicionario_de_dados.md", "metadados.json"):
        (pacote / arq).unlink(missing_ok=True)
    pacote.mkdir(parents=True, exist_ok=True)
    avisos = []
    vinc_fv = {}
    if (bruto / "vinculos_fv.json").exists():
        vinc_fv = json.loads((bruto / "vinculos_fv.json").read_text(encoding="utf-8"))
    meta_el = {"disponivel": False, "fase": cfg.get("MARKET_FASE", "1") == "1",
               "derivacoes": False, "tensao_na_faixa_model1": True,
               "indisponiveis": ["potência reativa (Q)", "correntes", "perdas", "ângulo de tensão",
                                 "potência nas linhas"]}
    passo, intervalos, data0 = None, None, None
    feitos = [c for c in CENARIOS if (bruto / f"result_{c}.csv").exists()]
    if feitos:
        erros_topo = validar_topologia(topologia)
        if erros_topo:
            raise ErroExportacao("topologia fora do formato: " + "; ".join(erros_topo))
        (pacote / "eletrico").mkdir()
        for c in feitos:
            cab, linhas = ler_csv(bruto / f"result_{c}.csv")
            novo_cab, saida, p, datas, av = converter_eletrico(cab, linhas, topologia, vinc_fv)
            avisos += [f"{c}: {a}" for a in av]
            passo, intervalos, data0 = p, len(saida), datas[0]
            meta_el["derivacoes"] = any(x.endswith("-tap") for x in novo_cab)
            for j, col in enumerate(novo_cab):
                if re.match(r"^DSS-0\.Bus-.+-V[123]_pu$", col):
                    vals = [numero(r[j]) for r in saida if numero(r[j]) is not None]
                    if vals and (min(vals) < 0.8 or max(vals) > 1.2) and not col.split("-")[2] in ("sourcebus",):
                        meta_el["tensao_na_faixa_model1"] = False
            dados = escrever_csv(pacote / "eletrico" / f"result_{c}.csv", novo_cab, saida)
            js = vincular(topologia, f"result_{c}.csv", dados)
            (pacote / "eletrico" / f"topologia_{c}.json").write_text(
                json.dumps(js, indent=4, ensure_ascii=False), encoding="utf-8")
        meta_el["disponivel"] = True
    # comunicacao
    meta_com = {"situacao": "", "avisos": []}
    arq_com = []
    if (bruto / "msg_trace.csv").exists() and passo:
        (pacote / "comunicacao").mkdir()
        trace = list(csv.DictReader(open(bruto / "msg_trace.csv", newline="", encoding="utf-8")))
        linhas, contagem = converter_comunicacao(trace, int(passo), intervalos)
        escrever_csv(pacote / "comunicacao" / "results_comunicacao.csv",
                     ["Tempo", "Origem", "Atributo", "Valor"], linhas)
        shutil.copy(bruto / "msg_trace.csv", pacote / "comunicacao" / "msg_trace.csv")
        arq_com = ["results_comunicacao.csv", "msg_trace.csv"]
        enlaces = None
        if (bruto / "tscc_links.csv").exists():
            shutil.copy(bruto / "tscc_links.csv", pacote / "comunicacao" / "tscc_links.csv")
            arq_com.append("tscc_links.csv")
            enlaces = list(csv.DictReader(open(bruto / "tscc_links.csv", newline="", encoding="utf-8")))
        cadastro = (json.loads((bruto / "agentes_rede.json").read_text(encoding="utf-8"))
                    if (bruto / "agentes_rede.json").exists() else None)
        xy = {}
        if caso and (Path(caso) / "nodes_xy.csv").exists():
            for r in csv.DictReader(open(Path(caso) / "nodes_xy.csv", newline="", encoding="utf-8")):
                xy[r["node"]] = (float(r["x_m"]), float(r["y_m"]))
        barras = {n["name"] for n in topologia.get("nodes", [])}
        conf, links, pos, av = metadados_comunicacao(cfg, cadastro, enlaces, xy, barras)
        meta_com["avisos"] += av
        for nome, obj in (("config.json", conf), ("links.json", links), ("posicoes.json", pos)):
            if obj is not None:
                (pacote / "comunicacao" / nome).write_text(json.dumps(obj, indent=2, ensure_ascii=False),
                                                         encoding="utf-8")
                arq_com.append(nome)
        meta_com.update(contagem=contagem, metadados=conf is not None,
                        situacao="Rede simulada pelo OMNeT++ do TSCC.")
    elif cfg.get("NET_BACKEND", "omnet") != "omnet":
        meta_com["situacao"] = ("Não há `comunicacao/`: esta execução não usou simulador de rede "
                                f"(`NET_BACKEND={cfg.get('NET_BACKEND')}`) e não registra o traço das mensagens.")
    else:
        meta_com["situacao"] = "Não há `comunicacao/`: a execução não gravou o traço das mensagens."
    # mercado
    arq_merc, meta_merc = [], {}
    for a in ARQ_MERCADO:
        if (bruto / a).exists():
            cab, linhas = ler_csv(bruto / a)
            erros = validar_mercado(a, cab, linhas)
            if erros:
                raise ErroExportacao("; ".join(erros))
            (pacote / "mercado").mkdir(exist_ok=True)
            shutil.copy(bruto / a, pacote / "mercado" / a)
            arq_merc.append(a)
    if {"market_series.csv", "transactions.csv"} <= set(arq_merc):
        minutos = passo / 60 if passo else 15
        meta_merc = reconciliar_mercado(ler_csv(bruto / "market_series.csv"),
                                        ler_csv(bruto / "transactions.csv"), minutos)
        meta_merc["passo_min"] = minutos
        meta_merc["passo_origem"] = "passo dos resultados elétricos" if passo else "passo de 15 min do caso (sem resultados elétricos)"
    # resumo
    resultado = []
    if (bruto / "run.json").exists():
        r = json.loads((bruto / "run.json").read_text(encoding="utf-8"))
        resultado.append(f"Negociação distribuída: {r['rounds']} rodadas, "
                         + ("convergiu" if r["converged"] else "não convergiu")
                         + f", {r.get('retransmissions', 0)} retransmissões.")
    elif (bruto / "history.json").exists():
        h = json.loads((bruto / "history.json").read_text(encoding="utf-8"))
        resultado.append(f"Negociação centralizada: {len(h)} rodadas (a co-simulação ainda não rodou).")
    if meta_com.get("contagem"):
        c = meta_com["contagem"]
        resultado.append(f"Comunicação: {c['mensagens']} mensagens entre {c['agentes']} agentes, "
                         f"{c['descartadas']} descartadas.")
    figuras = sorted(p.name for p in (pacote / "figuras").glob("*.png")) if (pacote / "figuras").is_dir() else []
    meta = {
        "execucao": pacote.name,
        "exportado_em": data or dt.date.today().strftime("%d/%m/%Y"),
        "configuracao": cfg,
        "configuracao_legivel": descrever_config(cfg),
        "outras_variaveis": outras_variaveis(cfg),
        "resultado": resultado,
        "referencia_temporal": {
            "passo_s": passo, "intervalos": intervalos,
            "inicio": data0.strftime(FORMATO_DATA) if data0 else None,
            "descricao_data": ("data e hora do fim de cada passo do Mosaik a partir de "
                               f"{data0.strftime(FORMATO_DATA)}; a data de calendário é uma referência "
                               "convencional da simulação, sem relação com o dia dos perfis de carga."
                               if data0 else "sem resultados elétricos"),
        },
        "eletrico": meta_el,
        "equipamentos": {"pvsystem": situacao_fv(topologia if feitos else None, caso),
                         "armazenamento": ("Armazenamento representado por elementos Load monofásicos "
                                           "`port_<barra>_<fase>`, positivos carregando e negativos "
                                           "descarregando." if meta_el["fase"] else
                                           "Armazenamento somado ao elemento Load de cada barra; não há "
                                           "elemento próprio na análise por barra.")},
        "mercado": meta_merc,
        "comunicacao": meta_com,
        "arquivos": {"eletrico": feitos, "comunicacao": arq_com, "mercado": arq_merc},
        "avisos": avisos,
    }
    meta_json = {k: v for k, v in meta.items() if k != "configuracao_legivel"}
    (pacote / "metadados.json").write_text(json.dumps(meta_json, indent=2, ensure_ascii=False, default=str),
                                           encoding="utf-8")
    escrever_documentacao(pacote, meta, figuras)
    erros = validar_pacote(pacote)
    if erros:
        raise ErroExportacao("pacote reprovado na validação: " + "; ".join(erros[:10]))
    if compactados:
        empacotar(pacote, Path(compactados) / f"{pacote.name}.zip", pacote.name)
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pacote")
    ap.add_argument("bruto")
    ap.add_argument("--caso", required=True)
    ap.add_argument("--compactar", metavar="PASTA")
    a = ap.parse_args()
    topo = topologia_opendss(a.caso) if any(
        (Path(a.bruto) / f"result_{c}.csv").exists() for c in CENARIOS) else {}
    try:
        meta = exportar(a.pacote, a.bruto, topo, a.caso, a.compactar, os.environ.get("OPENTES_DATA"))
    except ErroExportacao as e:
        raise SystemExit(f"!! exportacao interrompida: {e}") from None
    c = meta["comunicacao"].get("contagem")
    print(f"exportado: eletrico {meta['arquivos']['eletrico'] or '-'}, comunicacao "
          f"{c['mensagens'] if c else '-'} mensagens, mercado {len(meta['arquivos']['mercado'])} arquivos, "
          f"validacao ok")
    for av in meta["avisos"][:5]:
        print("   aviso:", av)


if __name__ == "__main__":
    main()
