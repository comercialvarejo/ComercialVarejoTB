"""
Extras do Painel de Vendedores (melhorias v17):
- historico (anos anteriores) para comparativo com o ano passado e clientes novos
- datas de compra por cliente (ciclo de recompra / clientes atrasados)
- devolucoes detalhadas, comissao
- sugestao de produto por cliente (co-ocorrencia de categorias)
- ranking da equipe por indicador
- fechamento do mes (snapshot)
- rentabilidade (somente admin) e conferencia das planilhas de metas
"""
import json, os, datetime as dt
from collections import defaultdict
import pandas as pd

FAT, POS, MIX = "FATURAMENTO", "POSITIVACAO", "MIX 3+ CATEGORIAS"
DIA0 = dt.date(2026, 1, 1)


def r2(x):
    return round(float(x), 2)


def dia_rel(s):
    """'2026-03-05' -> dias desde 01/01/2026 (negativo para 2025)."""
    try:
        return (dt.date(int(s[:4]), int(s[5:7]), int(s[8:10])) - DIA0).days
    except Exception:
        return None


# ------------------------------------------------------------------ por vendedor
def extras_rep(g, g_ant, clis, cats, mask26, mask_ant, primeira_empresa):
    """g = linhas 2026 do vendedor; g_ant = linhas de anos anteriores do vendedor."""
    cli_idx = {c[0]: i for i, c in enumerate(clis)}
    out = {}
    # ---- ano passado (2025), mesmo vendedor
    a25 = g_ant[g_ant["ano"] == 2025] if g_ant is not None and len(g_ant) else None
    fat25, pos25, mix25 = [0.0] * 12, [0] * 12, [0] * 12
    camp25 = {c: [0.0] * 12 for c in cats}
    cli25 = defaultdict(lambda: [0.0] * 12)
    if a25 is not None and len(a25):
        for m, v in a25.groupby("m")["FATURAMENTO"].sum().items():
            fat25[m - 1] = r2(v)
        for m, v in a25[~a25["dev"]].groupby("m")["CD.CLIENTE"].nunique().items():
            pos25[m - 1] = int(v)
        for c in cats:
            sub = a25[mask_ant[c].loc[a25.index]]
            for m, v in sub.groupby("m")["QT.TOTAL"].sum().items():
                camp25[c][m - 1] = r2(v)
        for (cl, m), v in a25.groupby(["CD.CLIENTE", "m"])["FATURAMENTO"].sum().items():
            if cl in cli_idx:
                cli25[cl][m - 1] = r2(v)
    out["ant"] = {"fat": fat25, "pos": pos25, "camp": camp25}
    out["cli25"] = [[cli_idx[c], v] for c, v in cli25.items()]

    # ---- comissao e devolucoes por categoria (kg) e detalhe
    com = [0.0] * 12
    for m, v in g.groupby("m")["TOTAL.COMISSAO"].sum().items():
        com[m - 1] = r2(v)
    out["comis"] = com
    dev = g[g["dev"]]
    out["campDev"] = {c: [0.0] * 12 for c in cats}
    for c in cats:
        sub = dev[mask26[c].loc[dev.index]]
        for m, v in sub.groupby("m")["QT.TOTAL"].sum().items():
            out["campDev"][c][m - 1] = r2(v)
    det = []
    for (m, cl, prod), gg in dev.groupby(["m", "CD.CLIENTE", "PRODUTO"]):
        det.append([int(m), cli_idx.get(cl, -1), prod, r2(gg["FATURAMENTO"].sum()), r2(gg["QT.TOTAL"].sum())])
    out["devol"] = det

    # ---- datas de compra por cliente (vendas): 2026 + ultimos meses de 2025
    vend = g[~g["dev"]]
    datas = defaultdict(set)
    for cl, dd in zip(vend["CD.CLIENTE"], vend["DIA"]):
        x = dia_rel(dd)
        if x is not None:
            datas[cl].add(x)
    if g_ant is not None and len(g_ant):
        va = g_ant[(~g_ant["dev"]) & (g_ant["DIA"] >= "2025-09-01")]
        for cl, dd in zip(va["CD.CLIENTE"], va["DIA"]):
            x = dia_rel(dd)
            if x is not None and cl in cli_idx:
                datas[cl].add(x)
    out["compras"] = [[cli_idx[c], sorted(v)] for c, v in datas.items() if c in cli_idx]
    # ---- primeira compra com o vendedor e na empresa
    prim = {}
    todos = pd.concat([g_ant[~g_ant["dev"]][["CD.CLIENTE", "DIA"]] if g_ant is not None and len(g_ant) else
                       pd.DataFrame(columns=["CD.CLIENTE", "DIA"]), vend[["CD.CLIENTE", "DIA"]]])
    for cl, dmin in todos.groupby("CD.CLIENTE")["DIA"].min().items():
        if cl in cli_idx:
            prim[cl] = [dmin, primeira_empresa.get(cl, dmin)]
    out["prim"] = [[cli_idx[c], v[0], v[1]] for c, v in prim.items()]
    return out


# ------------------------------------------------------------------ sugestoes
def sugestoes(df, cats, mask26, mes_atual, minimo=0.30, top=2):
    """Para cada cliente: categorias da campanha que ele nao comprou nos ultimos 3 meses e que
    clientes com perfil parecido compram (media de P(B|A) sobre as categorias que ele ja compra)."""
    ms = [m for m in range(mes_atual - 2, mes_atual + 1) if m >= 1]
    base = df[(df["m"].isin(ms)) & (~df["dev"])]
    comprou = defaultdict(set)
    for c in cats:
        sub = base[mask26[c].loc[base.index] & (base["QT.TOTAL"] > 0)]
        for cl in sub["CD.CLIENTE"].unique():
            comprou[cl].add(c)
    cnt = defaultdict(int)
    par = defaultdict(int)
    for s in comprou.values():
        for a in s:
            cnt[a] += 1
            for b in s:
                if a != b:
                    par[(a, b)] += 1
    sug = {}
    for cl, s in comprou.items():
        if not s:
            continue
        cand = []
        for b in cats:
            if b in s:
                continue
            sc = sum(par[(a, b)] / cnt[a] for a in s if cnt[a]) / len(s)
            if sc >= minimo:
                cand.append((round(sc, 2), b))
        cand.sort(reverse=True)
        if cand:
            sug[cl] = [[b, sc] for sc, b in cand[:top]]
    return sug


# ------------------------------------------------------------------ ranking
def ranking(dados, metas, premios_fn, todas_cats, teto_total):
    """dados: cd -> dict do painel. Retorna cd -> {mes: {cat: [posicao, total]}} por % atingido."""
    def real(d, c, m):
        if c == FAT:
            return d["meses"][m - 1][0]
        if c == POS:
            return d["pos"][m - 1]
        if c == MIX:
            return d["mix"][m - 1]
        return (d["camp"].get(c) or [0] * 12)[m - 1]

    rk = defaultdict(dict)
    for m in range(1, 13):
        pct = defaultdict(dict)
        premio = {}
        for cd, d in dados.items():
            mt = metas.get(cd, {}).get(str(m))
            if not mt:
                continue
            if not any(premios_fn(cd, m, c) for c in todas_cats):
                continue  # fora da campanha no mes (PREMIO_TOTAL = 0)
            soma = base = 0
            for c in todas_cats:
                cf = premios_fn(cd, m, c)
                if cf:
                    base += cf[0]
                if mt.get(c):
                    p = max(real(d, c, m), 0) / mt[c]
                    pct[c][cd] = p
                    if cf:
                        soma += cf[0] * min(p, cf[1])
            if base:
                premio[cd] = min(soma, base * teto_total) / base
        pct["PREMIO"] = premio
        for c, vals in pct.items():
            ordem = sorted(vals.items(), key=lambda kv: -kv[1])
            n = len(ordem)
            for i, (cd, _) in enumerate(ordem):
                rk[cd].setdefault(str(m), {})[c] = [i + 1, n]
    return rk


# ------------------------------------------------------------------ fechamento
def aplicar_fechamento(pasta, dados, metas, hoje, dia_fech=5, ano=2026):
    """Congela os numeros do mes quando o mes ja acabou e chegou o dia de fechamento do mes seguinte.
    Grava Fechamentos/fechamento_AAAA-MM.json; depois disso o painel usa esses numeros para o mes."""
    pf = os.path.join(pasta, "Fechamentos")
    os.makedirs(pf, exist_ok=True)
    meses_meta = sorted({int(m) for d in metas.values() for m in d})
    criados, usados = [], []
    for m in meses_meta:
        ano2, m2 = (ano + 1, 1) if m == 12 else (ano, m + 1)
        if hoje < dt.date(ano2, m2, dia_fech):
            continue
        arq = os.path.join(pf, f"fechamento_{ano}-{m:02d}.json")
        if not os.path.exists(arq):
            snap = {"mes": m, "fechado_em": hoje.isoformat(), "vendedores": {}}
            for cd, d in dados.items():
                snap["vendedores"][cd] = {"fat": d["meses"][m - 1][0], "pos": d["pos"][m - 1], "mix": d["mix"][m - 1],
                                          "camp": {c: v[m - 1] for c, v in d["camp"].items()}}
            json.dump(snap, open(arq, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            criados.append(m)
    for arq in sorted(os.listdir(pf)):
        if not (arq.startswith(f"fechamento_{ano}-") and arq.endswith(".json")):
            continue
        snap = json.load(open(os.path.join(pf, arq), encoding="utf-8"))
        m = int(snap["mes"])
        for cd, d in dados.items():
            v = snap["vendedores"].get(cd)
            if v is None:
                continue
            d["meses"][m - 1][0] = v["fat"]
            d["pos"][m - 1] = v["pos"]
            d["mix"][m - 1] = v["mix"]
            for c, x in v["camp"].items():
                if c in d["camp"]:
                    d["camp"][c][m - 1] = x
            d.setdefault("fech", {})[str(m)] = snap["fechado_em"]
        usados.append(m)
    return criados, usados


# ------------------------------------------------------------------ rentabilidade (admin)
def rentabilidade(df, reps):
    """Resultado comercial antes do custo do produto:
    faturamento - impostos (ICMS/PIS/COFINS) - frete - rapel - comissao."""
    out = {"reps": {}, "cat": {}, "cli": {}}
    d = df[df["CD.REPRESENTANTE"].isin(reps)]
    cols = ["FATURAMENTO", "FAT.LIQUIDO", "FRETE.TOTAL", "RAPEL.TOTAL", "TOTAL.COMISSAO"]

    def linha(g):
        s = g[cols].sum()
        res = s["FAT.LIQUIDO"] - s["FRETE.TOTAL"] - s["RAPEL.TOTAL"] - s["TOTAL.COMISSAO"]
        return [r2(s["FATURAMENTO"]), r2(s["FATURAMENTO"] - s["FAT.LIQUIDO"]), r2(s["FRETE.TOTAL"]),
                r2(s["RAPEL.TOTAL"]), r2(s["TOTAL.COMISSAO"]), r2(res), r2(g["QT.TOTAL"].sum())]

    for (cd, m), g in d.groupby(["CD.REPRESENTANTE", "m"]):
        out["reps"].setdefault(cd, {})[str(int(m))] = linha(g)
    for (c, m), g in d.groupby(["CATEGORIA", "m"]):
        out["cat"].setdefault(c, {})[str(int(m))] = linha(g)
    for m, gm in d.groupby("m"):
        rows = []
        for (cl, nome, cd), g in gm.groupby(["CD.CLIENTE", "CLIENTE", "CD.REPRESENTANTE"]):
            rows.append([cl, nome, reps[cd][0]] + linha(g))
        rows.sort(key=lambda r: -r[3])
        out["cli"][str(int(m))] = rows[:150]
    return out


# ------------------------------------------------------------------ conferencia das metas
def conferencia(metas, info, sup_metas, fil_metas, reps, dados, avisos, cats, mes_atual):
    linhas = []
    for a in avisos:
        linhas.append(("AVISO", a))
    ind = [FAT, POS, MIX] + list(cats)
    meses = sorted({int(m) for d in metas.values() for m in d})
    for m in meses:
        com = {cd for cd, d in metas.items() if str(m) in d}
        for cd in sorted(com, key=lambda c: reps.get(c, ("?",))[0]):
            mt = metas[cd][str(m)]
            nome = reps.get(cd, ("?",))[0]
            falta = [c for c in ind if not mt.get(c)]
            if falta:
                linhas.append(("INFO", f"{m:02d}/2026 {nome}: sem meta (vazio ou zero) em {', '.join(falta)}"))
        if m <= mes_atual:
            for cd, d in dados.items():
                if cd not in com and (d["meses"][m - 1][0] > 0):
                    linhas.append(("ATENCAO", f"{m:02d}/2026 {reps[cd][0]}: vendeu no mes mas nao tem meta"))
        for sup, porm in sup_metas.items():
            st = porm.get(str(m))
            if not st or not st.get(FAT):
                continue
            soma = sum(metas[cd][str(m)].get(FAT, 0) for cd in com if (cd in reps and norm_sup(reps[cd][1]) == sup))
            if soma and abs(soma - st[FAT]) / st[FAT] > 0.05:
                linhas.append(("INFO", f"{m:02d}/2026 equipe {sup}: meta da linha SUPERVISOR R$ {br(st[FAT])} x soma dos vendedores R$ {br(soma)}"))
        if str(m) in fil_metas and fil_metas[str(m)].get(FAT):
            tot = sum(v.get(str(m), {}).get(FAT, 0) for v in sup_metas.values())
            linhas.append(("INFO", f"{m:02d}/2026 filial: meta R$ {br(fil_metas[str(m)][FAT])}; soma das equipes R$ {br(tot)}"))
    return linhas


def br(x):
    return f"{x:,.0f}".replace(",", ".")


def norm_sup(s):
    import unicodedata, re
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().upper()
