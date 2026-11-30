"""
Painel de Vendedores GTF (v2) - HTML unico, dados criptografados por vendedor.

Uso:
  python build_painel.py --acum VendaAcum.csv --pasta <pasta Painel> --template painel_template.html
         [--ate AAAA-MM-DD]   (opcional: corta os dados nesta data, para conferencia)

Na <pasta Painel>:
  Usuarios_Painel.xlsx   logins e senhas (criado/atualizado automaticamente)
  Campanha_2026.xlsx     de-para das categorias da campanha, regra do mix e premios (criado se nao existir)
  Metas/*.xlsx           metas mensais (modelo: Metas_MODELO.xlsx)
  Painel_Vendedores.html saida

Regras (iguais ao Power BI):
  - mes = coluna MES (mm/aa); dia = DATA.E.S
  - FATURAMENTO = soma de FATURAMENTO (vendas - devolucoes)
  - categorias de campanha = soma de QT.TOTAL (kg) conforme de-para
  - POSITIVACAO = clientes distintos com venda no mes
  - MIX 3+ CATEGORIAS = clientes com >= N SKUs distintos (vendas) nas categorias do mix
  - premio = premio cheio x min(% atingido, teto)
"""
import argparse, base64, glob, gzip, json, os, re, secrets, string, datetime as dt, unicodedata
import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Alignment
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extras_painel as EX

ANO = 2026
PBKDF2_ITER = 250_000
MESES_PT = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]
FAT, POS, MIX = "FATURAMENTO", "POSITIVACAO", "MIX 3+ CATEGORIAS"
COLS = ["CD.REPRESENTANTE", "REPRESENTANTE", "SUPERVISOR", "MES", "DATA.E.S", "DATA.NF", "NF", "CD.EMPRESA",
        "FATURAMENTO", "FAT.LIQUIDO", "QT.TOTAL", "TP_FATUR", "CATEGORIA", "GRUPO", "PRODUTO", "CD.PRODUTO",
        "CD.CLIENTE", "CLIENTE", "CIDADE", "ESTADO", "REDE", "FRETE.TOTAL", "RAPEL.TOTAL", "TOTAL.COMISSAO"]
AZUL = "E1351F"


def b64(b):
    return base64.b64encode(b).decode()


def r2(x):
    return round(float(x), 2)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip().upper()


def cabecalho(ws, larguras):
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=AZUL)
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for col, w in larguras.items():
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"


# ================================================================ configuracao da campanha
REGRAS_PADRAO = [
    # MES (vazio = todos), CATEGORIA_CAMPANHA, CAMPO, VALOR, ACAO, OBS
    ("", "IQF", "CATEGORIA", "IQF", "INCLUIR", ""),
    ("", "BANDEJA", "GRUPO_CONTEM", "BANDEJA", "INCLUIR", "todos os grupos com BANDEJA no nome"),
    ("", "BATATAS", "GRUPO", "BATATAS", "INCLUIR", "regra do supervisor: apenas batata de 400 g"),
    ("", "BATATAS", "PRODUTO_CONTEM", "PACOTE 1,1 KG", "EXCLUIR", ""),
    ("", "BATATAS", "PRODUTO_CONTEM", "PACOTE 2 KG", "EXCLUIR", ""),
    ("", "EMPANADOS", "GRUPO", "PROCESSADOS", "INCLUIR", ""),
    ("", "EMPANADO TILAPIA", "PRODUTO_CONTEM", "ISCAS DE TILAPIA", "INCLUIR", "regra do supervisor: apenas iscas de tilapia"),
    ("", "TILAPIA", "GRUPO", "TILAPIAS", "INCLUIR", ""),
    ("", "LASANHAS", "GRUPO", "MASSAS CONGELADAS", "INCLUIR", ""),
    ("", "PAO DE QUEIJO", "GRUPO", "PAO DE QUEIJO", "INCLUIR", ""),
    ("", "VEGETAIS", "GRUPO", "VEGETAIS", "INCLUIR", "regra do supervisor: anel de cebola, polenta e mandioca"),
    ("", "VEGETAIS", "GRUPO", "POLENTA", "INCLUIR", ""),
    ("", "VEGETAIS", "GRUPO", "MANDIOCA", "INCLUIR", ""),
    ("", "NATALINO", "GRUPO", "FRANGO INTEIRO NATALINO", "INCLUIR", ""),
]
PESOS_PADRAO = [
    # MES (vazio = todos), CATEGORIA (interna), ROTULO (como aparece), SUBTITULO, PESO, TETO
    ("", MIX, "POSITIVAÇÃO MIX 3+", "4º Ind. · Positivação", 0.14, 1.5),
    ("", POS, "CLIENTES ATENDIDOS", "2º Ind. · Positivação", 0.10, 1.5),
    ("", "EMPANADO TILAPIA", "EMPANADOS DE PEIXE", "1º Ind. · Volume Mix", 0.09, 1.5),
    ("", "BATATAS", "BATATAS", "1º Ind. · Volume Mix", 0.09, 1.5),
    ("", "TILAPIA", "TILÁPIA", "1º Ind. · Volume Mix", 0.09, 1.5),
    ("", "PAO DE QUEIJO", "PÃO DE QUEIJO", "1º Ind. · Volume Mix", 0.09, 1.5),
    ("", "VEGETAIS", "VEGETAIS", "1º Ind. · Volume Mix", 0.09, 1.5),
    ("", FAT, "FATURAMENTO", "3º Ind. · Faturamento", 0.06, 1.5),
    ("", "IQF", "IQF", "1º Ind. · Volume Mix", 0.05, 1.5),
    ("", "EMPANADOS", "EMPANADOS DE FRANGO", "1º Ind. · Volume Mix", 0.05, 1.5),
    ("", "LASANHAS", "LASANHAS", "1º Ind. · Volume Mix", 0.05, 1.5),
    ("", "BANDEJA", "BANDEJA", "1º Ind. · Volume Mix", 0.05, 1.5),
    ("", "NATALINO", "AVE NATALINA", "1º Ind. · Volume Mix", 0.05, 1.5),
]
REGRAS_TEXTO_PADRAO = [
    ("", "VEGETAIS", "Entram as vendas de Anel de Cebola, Polenta e Mandioca"),
    ("", "EMPANADO DE TILÁPIA", "Entram APENAS as vendas de Iscas de Tilápia"),
    ("", "BATATA", "Entram APENAS as vendas de Batata 400g"),
]
PREMIO_TOTAL_PADRAO = 3000.0  # bate com o print de nov/26 do Pedro: peso x 3.000 = premio cheio de cada item


def criar_config(path, link="", mestra="0000"):
    wb = Workbook()
    ws = wb.active
    ws.title = "Categorias"
    ws.append(["MES", "CATEGORIA_CAMPANHA", "CAMPO", "VALOR", "ACAO", "OBS"])
    for r in REGRAS_PADRAO:
        ws.append(list(r))
    cabecalho(ws, {"A": 8, "B": 24, "C": 18, "D": 40, "E": 10, "F": 50})
    ws2 = wb.create_sheet("Mix")
    ws2.append(["PARAMETRO", "VALOR"])
    ws2.append(["CATEGORIAS_DO_MIX", "MARCAS GTFOODS; TILAPIA"])
    ws2.append(["MINIMO_SKUS", 3])
    cabecalho(ws2, {"A": 22, "B": 40})
    wp = wb.create_sheet("Pesos")
    wp.append(["MES", "CATEGORIA", "ROTULO", "SUBTITULO", "PESO", "TETO"])
    for r in PESOS_PADRAO:
        wp.append(list(r))
    cabecalho(wp, {"A": 8, "B": 22, "C": 26, "D": 26, "E": 10, "F": 8})
    for r in range(2, wp.max_row + 1):
        wp.cell(r, 5).number_format = "0%"
        wp.cell(r, 6).number_format = "0%"
    wr = wb.create_sheet("Regras")
    wr.append(["MES", "TITULO", "TEXTO"])
    for r in REGRAS_TEXTO_PADRAO:
        wr.append(list(r))
    cabecalho(wr, {"A": 8, "B": 24, "C": 70})
    ws3 = wb.create_sheet("Premios")
    ws3.append(["MES", "CD.REPRESENTANTE", "PREMIO_TOTAL", "OBS"])
    ws3.append(["", "", PREMIO_TOTAL_PADRAO, "vale para todos; para um vendedor ou mes diferente, acrescente uma linha"])
    cabecalho(ws3, {"A": 8, "B": 18, "C": 16, "D": 70})
    ws3.cell(2, 3).number_format = '"R$" #,##0.00'
    ws4 = wb.create_sheet("Config")
    ws4.append(["PARAMETRO", "VALOR"])
    ws4.append(["LINK_ENVIO_METAS", link])
    ws4.append(["SENHA_MESTRA", mestra])
    ws4.append(["", "SENHA_MESTRA abre o painel de qualquer login. Deixe em branco para desligar."])
    ws4.append(["TETO_PREMIO_TOTAL", 1.5])
    ws4.cell(ws4.max_row, 2).number_format = "0%"
    ws4.append(["", "TETO_PREMIO_TOTAL: maximo do premio a receber, em % do PREMIO_TOTAL (150% = R$ 4.500 sobre R$ 3.000)."])
    cabecalho(ws4, {"A": 22, "B": 90})
    info = wb.create_sheet("Como usar")
    for linha in [
        "CATEGORIAS: quais produtos entram em cada categoria da campanha (realizado em kg).",
        "  MES vazio = todos os meses; MES = 11 so novembro. CAMPO: GRUPO, GRUPO_CONTEM, CATEGORIA, PRODUTO_CONTEM ou CD.PRODUTO.",
        "PESOS: peso de cada indicador na campanha (soma 100%). ROTULO e SUBTITULO aparecem no quadro 'Indicadores da Campanha'.",
        "REGRAS: textos do bloco 'O que conta em cada categoria' do painel.",
        "PREMIOS: PREMIO_TOTAL = premio maximo do vendedor com 100% em tudo. Premio de cada item = PESO x PREMIO_TOTAL x min(% atingido, TETO). PREMIO_TOTAL = 0 para um vendedor = ele fica fora da campanha (some a aba Campanha dele e ele sai dos rankings).",
        "  Linha com CD.REPRESENTANTE e/ou MES vale so para ele/aquele mes (a mais especifica vence).",
        "MIX: clientes com pelo menos MINIMO_SKUS produtos diferentes nas categorias listadas.",
    ]:
        info.append([linha])
    info.column_dimensions["A"].width = 130
    wb.save(path)


def _mes(v):
    v = str(v).strip().split(".")[0]
    return int(v) if v else None


def ler_config(path):
    if os.path.exists(path):  # migra arquivo antigo (sem Pesos) preservando link e senha mestra
        nomes = load_workbook(path, read_only=True).sheetnames
        if "Pesos" not in nomes:
            link, mestra = "", "0000"
            if "Config" in nomes:
                cf = pd.read_excel(path, sheet_name="Config", dtype=str).fillna("")
                d = dict(zip(cf.iloc[:, 0].map(norm), cf.iloc[:, 1]))
                link, mestra = d.get("LINK_ENVIO_METAS", ""), d.get("SENHA_MESTRA", "0000")
            criar_config(path, link, mestra)
    else:
        criar_config(path)
    cat = pd.read_excel(path, sheet_name="Categorias", dtype=str).fillna("")
    regras = [{"mes": _mes(r["MES"]), "cat": norm(r["CATEGORIA_CAMPANHA"]), "campo": norm(r["CAMPO"]),
               "valor": norm(r["VALOR"]), "acao": norm(r["ACAO"]) or "INCLUIR"}
              for _, r in cat.iterrows() if r["CATEGORIA_CAMPANHA"].strip()]
    mix = pd.read_excel(path, sheet_name="Mix", dtype=str).fillna("")
    mixd = {norm(a): b for a, b in zip(mix.iloc[:, 0], mix.iloc[:, 1])}
    mix_cats = [norm(x) for x in mixd.get("CATEGORIAS_DO_MIX", "MARCAS GTFOODS; TILAPIA").split(";") if x.strip()]
    mix_min = int(float(mixd.get("MINIMO_SKUS", 3) or 3))
    pw = pd.read_excel(path, sheet_name="Pesos", dtype=str).fillna("")
    pesos = []
    for _, r in pw.iterrows():
        if not r["CATEGORIA"].strip() or not r["PESO"].strip():
            continue
        peso = float(r["PESO"].replace("%", "").replace(",", "."))
        peso = peso / 100 if peso > 1 else peso
        teto = r["TETO"].strip()
        teto = float(teto.replace("%", "").replace(",", ".")) if teto else 1.5
        teto = teto / 100 if teto > 10 else teto
        c = norm(r["CATEGORIA"])
        c = "POSITIVACAO" if c.startswith("POSITIVA") else (MIX if c.startswith("MIX") else ALIAS_CAT.get(c, c))
        pesos.append({"mes": _mes(r["MES"]), "cat": c, "rotulo": r["ROTULO"].strip() or c,
                      "sub": r["SUBTITULO"].strip(), "peso": peso, "teto": teto})
    rg = pd.read_excel(path, sheet_name="Regras", dtype=str).fillna("")
    regras_txt = [{"mes": _mes(r["MES"]), "titulo": r["TITULO"].strip(), "texto": r["TEXTO"].strip()}
                  for _, r in rg.iterrows() if r["TITULO"].strip()]
    wsp = load_workbook(path, data_only=True)["Premios"]
    totais = []
    for r in list(wsp.iter_rows(values_only=True))[1:]:
        if not r or len(r) < 3 or num(r[2]) is None:
            continue
        totais.append({"mes": _mes(r[0] if r[0] is not None else ""), "cd": (str(r[1]).strip().split(".")[0] if r[1] not in (None, "") else None),
                       "total": num(r[2])})
    cf = pd.read_excel(path, sheet_name="Config", dtype=str).fillna("")
    d = dict(zip(cf.iloc[:, 0].map(norm), cf.iloc[:, 1]))
    link, mestra = d.get("LINK_ENVIO_METAS", "").strip(), d.get("SENHA_MESTRA", "0000").strip()
    if "TETO_PREMIO_TOTAL" not in d:
        wb = load_workbook(path)
        ws = wb["Config"]
        ws.append(["TETO_PREMIO_TOTAL", 1.5])
        ws.cell(ws.max_row, 2).number_format = "0%"
        ws.append(["", "TETO_PREMIO_TOTAL: maximo do premio a receber, em % do PREMIO_TOTAL (150% = R$ 4.500 sobre R$ 3.000)."])
        wb.save(path)
        teto_total = 1.5
    else:
        t = num(d["TETO_PREMIO_TOTAL"]) or 1.5
        teto_total = t / 100 if t > 10 else t  # 150 (ou 150%) -> 1.5
    dia_fech = int(num(d.get("DIA_FECHAMENTO", "")) or 0)
    if not dia_fech:
        wb = load_workbook(path)
        ws = wb["Config"]
        ws.append(["DIA_FECHAMENTO", 5])
        ws.append(["", "DIA_FECHAMENTO: no dia 5 do mes seguinte o painel congela os numeros do mes (pasta Fechamentos). Apague o arquivo do mes para reabrir."])
        wb.save(path)
        dia_fech = 5
    premios = {"pesos": pesos, "totais": totais, "teto_total": teto_total, "dia_fech": dia_fech}
    return regras, mix_cats, mix_min, premios, link, mestra, regras_txt


def pesos_do_mes(pesos, mes):
    """Pesos do mes: linhas com MES = mes substituem as gerais da mesma categoria."""
    out = {}
    for p in pesos:
        if p["mes"] in (None, mes):
            if p["cat"] not in out or p["mes"] == mes:
                out[p["cat"]] = p
    return out


def premio_para(premios, cd, mes, cat):
    p = pesos_do_mes(premios["pesos"], mes).get(cat)
    if not p:
        return None
    best, score = None, -1
    for t in premios["totais"]:
        if (t["mes"] and t["mes"] != mes) or (t["cd"] and t["cd"] != cd):
            continue
        sc = (2 if t["cd"] else 0) + (1 if t["mes"] else 0)
        if sc > score:
            best, score = t, sc
    if not best or not best["total"] or best["total"] <= 0:
        return None  # PREMIO_TOTAL = 0 -> vendedor fora da campanha (ex.: campanha propria)
    return [round(p["peso"] * best["total"], 2), p["teto"]]


def mascara(df, campo, valor):
    if campo == "GRUPO":
        return df["GRUPO_N"] == valor
    if campo == "GRUPO_CONTEM":
        return df["GRUPO_N"].str.contains(valor, regex=False)
    if campo == "CATEGORIA":
        return df["CATEGORIA_N"] == valor
    if campo == "PRODUTO_CONTEM":
        return df["PRODUTO_N"].str.contains(valor, regex=False)
    if campo in ("CD.PRODUTO", "CODIGO"):
        return df["CD.PRODUTO"].str.strip().str.upper() == valor
    raise ValueError(f"CAMPO desconhecido na configuracao: {campo}")


# ================================================================ dados
def carregar(acum, ate=None):
    """Retorna (df do ano atual, df dos anos anteriores)."""
    bruto = pd.read_csv(acum, sep=";", dtype=str, usecols=COLS, encoding="utf-8")
    bruto = bruto[bruto["MES"].fillna("").str.match(r"^\d{2}/\d{2}$")].copy()
    bruto["ano"] = 2000 + bruto["MES"].str[-2:].astype(int)
    if ate:
        bruto = bruto[(bruto["ano"] < ANO) | (bruto["DATA.E.S"] <= ate)]
    for c in ["FATURAMENTO", "FAT.LIQUIDO", "QT.TOTAL", "FRETE.TOTAL", "RAPEL.TOTAL", "TOTAL.COMISSAO"]:
        bruto[c] = pd.to_numeric(bruto[c].str.replace(",", ".", regex=False), errors="coerce").fillna(0.0)
    bruto["m"] = bruto["MES"].str[:2].astype(int)  # 1..12
    bruto["dev"] = bruto["TP_FATUR"].eq("E")
    for c in ["CATEGORIA", "GRUPO", "PRODUTO", "CLIENTE", "CIDADE", "ESTADO", "REDE", "SUPERVISOR", "CD.CLIENTE"]:
        bruto[c] = bruto[c].fillna("").str.strip()
    bruto["CATEGORIA"] = bruto["CATEGORIA"].replace("", "SEM CATEGORIA")
    bruto["GRUPO_N"] = bruto["GRUPO"].map(norm)
    bruto["CATEGORIA_N"] = bruto["CATEGORIA"].map(norm)
    bruto["PRODUTO_N"] = bruto["PRODUTO"].map(norm)
    bruto["DIA"] = bruto["DATA.E.S"].fillna(bruto["DATA.NF"])
    df = bruto[bruto["ano"] == ANO].copy()
    ant = bruto[bruto["ano"] < ANO].copy()
    return df, ant


def aplicar_campanha(df, regras):
    """Retorna dict cat -> mascara booleana (por linha), respeitando regras por mes."""
    cats = []
    for r in regras:
        if r["cat"] not in cats:
            cats.append(r["cat"])
    out = {}
    for c in cats:
        inc = pd.Series(False, index=df.index)
        exc = pd.Series(False, index=df.index)
        for r in regras:
            if r["cat"] != c:
                continue
            msk = mascara(df, r["campo"], r["valor"])
            if r["mes"]:
                msk = msk & (df["m"] == r["mes"])
            if r["acao"] == "EXCLUIR":
                exc |= msk
            else:
                inc |= msk
        out[c] = inc & ~exc
    return cats, out


def por_mes(g, col):
    arr = [0.0] * 12
    for m, v in g.groupby("m")[col].sum().items():
        arr[int(m) - 1] = r2(v)
    return arr


def dados_rep(g, cats, camp_mask, mix_cats, mix_min):
    vend = g[~g["dev"]]
    meses = []
    for m in range(1, 13):
        gm = g[g["m"] == m]
        vm = gm[~gm["dev"]]
        meses.append([r2(gm["FATURAMENTO"].sum()), r2(vm["FATURAMENTO"].sum()), r2(gm[gm["dev"]]["FATURAMENTO"].sum()),
                      r2(gm["FAT.LIQUIDO"].sum()), r2(gm["QT.TOTAL"].sum()), int(vm["CD.CLIENTE"].nunique()),
                      int(vm.drop_duplicates(["CD.EMPRESA", "NF"]).shape[0])])
    # realizado por categoria da campanha
    camp = {c: por_mes(g[camp_mask[c].loc[g.index]], "QT.TOTAL") for c in cats}
    # clientes (indice local)
    cli_tab = g.drop_duplicates("CD.CLIENTE").set_index("CD.CLIENTE")[["CLIENTE", "CIDADE", "ESTADO"]]
    cli_ids = list(cli_tab.index)
    cli_idx = {c: i for i, c in enumerate(cli_ids)}
    clis = [[c, cli_tab.at[c, "CLIENTE"], cli_tab.at[c, "CIDADE"], cli_tab.at[c, "ESTADO"]] for c in cli_ids]
    # por mes e cliente: faturamento e kg por categoria da campanha
    mcli = []
    for m in range(1, 13):
        gm = g[g["m"] == m]
        rows = []
        if len(gm):
            fat_c = gm.groupby("CD.CLIENTE")["FATURAMENTO"].sum()
            pos_c = set(gm[~gm["dev"]]["CD.CLIENTE"])
            kgcat = {}
            for ci, c in enumerate(cats):
                s = gm[camp_mask[c].loc[gm.index]].groupby("CD.CLIENTE")["QT.TOTAL"].sum()
                for cl, v in s.items():
                    if abs(v) > 0.001:
                        kgcat.setdefault(cl, {})[ci] = r2(v)
            for cl in fat_c.index:
                rows.append([cli_idx[cl], r2(fat_c[cl]), 1 if cl in pos_c else 0, kgcat.get(cl, {})])
        mcli.append(rows)
    # cobertura de SKUs (mix)
    skus, sku_idx, cob, mixn = [], {}, [], []
    mixbase = vend[vend["CATEGORIA_N"].isin(mix_cats)]
    for m in range(1, 13):
        gm = mixbase[mixbase["m"] == m]
        lst = []
        for cl, gc in gm.groupby("CD.CLIENTE"):
            ids = []
            for cdp, gp in gc.groupby("CD.PRODUTO"):
                k = cdp
                if k not in sku_idx:
                    sku_idx[k] = len(skus)
                    skus.append(f'{gp.iloc[0]["GRUPO"]} - {gp.iloc[0]["PRODUTO"]}')
                ids.append(sku_idx[k])
            lst.append([cli_idx[cl], sorted(ids)])
        cob.append(lst)
        mixn.append(sum(1 for _, ids in lst if len(ids) >= mix_min))
    # clientes x mes (ano) e produtos, para a aba Clientes
    clientes = []
    for cl, gc in g.groupby("CD.CLIENTE"):
        vc = gc[~gc["dev"]]
        clientes.append([cli_idx[cl], por_mes(gc, "FATURAMENTO"), por_mes(gc, "QT.TOTAL"),
                         vc["DIA"].max() if len(vc) else ""])
    produtos = []
    for (cdp, nome), gp in g.groupby(["CD.PRODUTO", "PRODUTO"]):
        produtos.append([nome, gp.iloc[0]["GRUPO"], por_mes(gp, "FATURAMENTO"), por_mes(gp, "QT.TOTAL")])
    dias = {k: r2(v) for k, v in g.groupby("DIA")["FATURAMENTO"].sum().items()}
    return {"meses": meses, "camp": camp, "pos": [r[5] for r in meses], "mix": mixn, "clis": clis,
            "mcli": mcli, "skus": skus, "cob": cob, "clientes": clientes, "produtos": produtos, "dias": dias}


def dados_vazios(cats):
    z = lambda: [0.0] * 12
    return {"meses": [[0, 0, 0, 0, 0, 0, 0] for _ in range(12)], "camp": {c: z() for c in cats}, "pos": [0] * 12,
            "mix": [0] * 12, "clis": [], "mcli": [[] for _ in range(12)], "skus": [], "cob": [[] for _ in range(12)],
            "clientes": [], "produtos": [], "dias": {}}


# ================================================================ metas
def parse_mes(v):
    if v is None or v == "":
        return None
    if isinstance(v, (dt.date, dt.datetime)):
        return v.month if v.year == ANO else None
    if isinstance(v, (int, float)) and v > 40000:  # data serial do Excel
        d = dt.date(1899, 12, 30) + dt.timedelta(days=int(v))
        return d.month if d.year == ANO else None
    s = norm(v)
    m = re.match(r"^(\d{1,2})(?:[/\-.](\d{2,4}))?$", s)
    if m:
        ano = m.group(2)
        if ano and int(ano[-2:]) != ANO % 100:
            return None
        return int(m.group(1))
    m = re.match(r"^(\d{4})[/\-.](\d{1,2})", s)
    if m:
        return int(m.group(2)) if int(m.group(1)) == ANO else None
    for i, nm in enumerate(MESES_PT):
        if s.startswith(nm):
            m2 = re.search(r"(\d{2,4})$", s)
            if m2 and int(m2.group(1)[-2:]) != ANO % 100:
                return None
            return i + 1
    return None


def criar_modelo_metas(path, reps, cats, mes_modelo):
    """Modelo no formato que os supervisores ja usam: uma aba por supervisor."""
    ordem = ["BANDEJA", "IQF", "EMPANADO TILAPIA", "EMPANADOS", "BATATAS", "PAO DE QUEIJO", "TILAPIA", "VEGETAIS",
             "LASANHAS", "NATALINO"]
    colcats = [c for c in ordem if c in cats] + [c for c in cats if c not in ordem]
    head = ["GESTAO", "VENDEDOR/CATEGORIA"] + colcats + [FAT, POS, "MIX 3+ PRODUTOS"]
    wb = Workbook()
    wb.remove(wb.active)
    sups = sorted({s for _, s in reps.values() if s})
    for sup in sups:
        ws = wb.create_sheet(norm(sup).split()[0][:28] or "EQUIPE")
        ws.append(head)
        ws.append([sup, "SUPERVISOR"] + [None] * (len(head) - 2))
        for cd, (nome, s2) in sorted(reps.items(), key=lambda kv: kv[1][0]):
            if s2 == sup and not cd.startswith("NOVO-"):
                ws.append([norm(sup).split()[0], nome] + [None] * (len(head) - 2))
        cabecalho(ws, {"A": 26, "B": 44})
        ws.row_dimensions[1].height = 34
        amarelo = PatternFill("solid", fgColor="FFFF00")
        for j in range(1, len(head) + 1):
            ws.cell(2, j).fill = amarelo
            if j > 2:
                ws.column_dimensions[ws.cell(1, j).column_letter].width = 13
                for r in range(2, ws.max_row + 1):
                    ws.cell(r, j).number_format = '"R$" #,##0.00' if head[j - 1] == FAT else '#,##0'
        ws.freeze_panes = "C2"
    info = wb.create_sheet("Como preencher")
    for linha in [
        "Uma aba por supervisor, no mesmo formato da planilha de metas que os supervisores ja enviam.",
        "Linha SUPERVISOR = meta da equipe (usada na visao 'Toda a equipe'). Demais linhas = meta de cada vendedor.",
        "FATURAMENTO em R$; POSITIVACAO e MIX 3+ em numero de clientes; demais categorias em kg.",
        "O painel identifica o vendedor pelo NOME (igual ao da ACUM). Vendedor novo, sem venda ainda, tambem e aceito.",
        "MES: coloque o mes no nome do arquivo (ex.: 'Metas Rafael Dezembro.xlsx'). Sem isso, vale o mes em que o arquivo foi salvo.",
        "Salve na pasta Painel\\Metas. Arquivo novo do mesmo mes substitui o anterior; a ACUM nao mexe nas metas.",
    ]:
        info.append([linha])
    info.column_dimensions["A"].width = 120
    wb.save(path)


MESES_NOME = ["JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO",
              "OUTUBRO", "NOVEMBRO", "DEZEMBRO"]
ALIAS_CAT = {"AVE NATALINA": "NATALINO", "NATALINA": "NATALINO", "EMPANADO DE TILAPIA": "EMPANADO TILAPIA",
             "BATATA": "BATATAS", "LASANHA": "LASANHAS", "VEGETAL": "VEGETAIS", "EMPANADO": "EMPANADOS"}


def cat_coluna(h):
    h = norm(h)
    if h.startswith("POSITIVA"):
        return POS
    if h.startswith("MIX"):
        return MIX
    if h.startswith("FATURAMENTO"):
        return FAT
    return ALIAS_CAT.get(h, h)


def mes_do_arquivo(nome_arq, abas, quando_ts):
    """Mes da meta: pelo nome do arquivo ou da aba (ex.: 'Metas Rafael Dezembro', '12-2026');
    se nao houver, pelo mes em que o arquivo foi salvo."""
    textos = [norm(os.path.splitext(os.path.basename(nome_arq))[0])] + [norm(a) for a in abas]
    for t in textos:
        for i, nm in enumerate(MESES_NOME):
            if nm in t:
                return i + 1, "nome"
        tok = re.split(r"[^A-Z0-9]+", t)
        for i, nm in enumerate(MESES_PT):
            if nm in tok:
                return i + 1, "nome"
        m = re.search(r"(?<!\d)(0?[1-9]|1[0-2])[\-_./ ](?:20)?" + str(ANO)[2:] + r"(?!\d)", t)
        if m:
            return int(m.group(1)), "nome"
        m = re.search(str(ANO) + r"[\-_./ ](0?[1-9]|1[0-2])(?!\d)", t)
        if m:
            return int(m.group(1)), "nome"
    d = dt.datetime.fromtimestamp(quando_ts)
    return (d.month if d.year == ANO else None), "data"


def num(v):
    """Numero vindo do Excel: aceita 1234.5, 1.234,56, R$ 3.000,00, 150% (vira 150)."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = re.sub(r"[^\d,.\-]", "", str(v))
    if not t:
        return None
    try:
        if "," in t:  # formato brasileiro
            return float(t.replace(".", "").replace(",", "."))
        if t.count(".") == 1 and len(t.split(".")[1]) != 3:  # decimal com ponto (1.5)
            return float(t)
        return float(t.replace(".", ""))  # 3.000 -> 3000
    except ValueError:
        return None


def casar_nome(nome, por_nome):
    """por_nome: {nome normalizado: cd}. Exato, depois parecido, depois por palavras."""
    import difflib
    n = norm(nome)
    if n in por_nome:
        return por_nome[n]
    m = difflib.get_close_matches(n, list(por_nome), n=1, cutoff=0.88)
    if m:
        return por_nome[m[0]]
    tk = set(n.split())
    cands = [k for k in por_nome if tk and tk <= set(k.split())]
    if len(cands) == 1:
        return por_nome[cands[0]]
    return None


def ler_metas(pasta_metas, reps, mtimes=None, ignorar=()):
    """Le as planilhas de metas da pasta Metas (formato do supervisor ou o modelo antigo).
    Para cada vendedor e mes vale a planilha salva por ultimo; a ACUM nao altera metas.
    Retorna metas[cd][mes], info[cd][mes], sup_metas[supervisor][mes], novos{cd:(nome,sup)}, lidos, avisos."""
    mtimes = mtimes or {}
    por_nome = {norm(n): cd for cd, (n, s) in reps.items()}
    sup_por_curto = {}
    for _, s in reps.values():
        if s:
            sup_por_curto.setdefault(norm(s).split()[0], set()).add(s)
    sups_acum = sorted({s for _, s in reps.values() if s})

    def resolve_sup(g):
        """'LEONARDO MERELLES' -> 'LEONARDO MERELLES GONSALVES' (nome do supervisor na ACUM)."""
        n = norm(g)
        for s0 in sups_acum:
            if norm(s0) == n:
                return s0
        tk = set(n.split())
        c = [s0 for s0 in sups_acum if tk and tk <= set(norm(s0).split())]
        if len(c) == 1:
            return c[0]
        c = [s0 for s0 in sups_acum if n and norm(s0).split()[0] == n.split()[0]]
        return c[0] if len(c) == 1 else g

    metas, info, sup_metas, novos = {}, {}, {}, {}
    fil_metas = {}
    lidos, avisos = [], []

    def quando(arq):
        ms = mtimes.get(os.path.basename(arq))
        return ms / 1000 if ms else os.path.getmtime(arq)

    arquivos = sorted((a for a in glob.glob(os.path.join(pasta_metas, "*.xlsx")) if not os.path.basename(a).startswith("~$")),
                      key=quando)
    for arq in arquivos:
        base = os.path.basename(arq)
        try:
            wb = load_workbook(arq, data_only=True, read_only=True)
        except Exception as e:
            avisos.append(f"{base}: nao consegui abrir ({e})")
            continue
        q = quando(arq)
        data_arq = dt.datetime.fromtimestamp(q).strftime("%Y-%m-%d %H:%M")
        mes_arq, origem = mes_do_arquivo(base, wb.sheetnames, q)
        novas, novas_sup, novas_fil = {}, {}, {}
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            hi = next((i for i, r in enumerate(rows[:15]) if any(norm(c).startswith("VENDEDOR") for c in r if c is not None)), None)
            if hi is not None:  # ---------- formato do supervisor
                head = [norm(c) if c is not None else "" for c in rows[hi]]
                i_v = next(i for i, h in enumerate(head) if h.startswith("VENDEDOR"))
                i_g = next((i for i, h in enumerate(head) if h.startswith("GESTA") or h.startswith("SUPERVIS")), None)
                i_m = next((i for i, h in enumerate(head) if h in ("MES", "MES/ANO")), None)
                cols = {i: cat_coluna(h) for i, h in enumerate(head) if h and i not in (i_v, i_g, i_m)}
                sup_cheio = None
                for r in rows[hi + 1:]:
                    r = r + [None] * (len(head) - len(r))
                    vend = str(r[i_v]).strip() if r[i_v] is not None else ""
                    vals = {c: num(r[i]) for i, c in cols.items() if num(r[i]) is not None}
                    if not vend or not vals:
                        continue
                    mes = (parse_mes(r[i_m]) if i_m is not None else None) or mes_arq
                    if not mes:
                        avisos.append(f"{base}: nao identifiquei o mes (coloque o mes no nome do arquivo, ex.: 'Metas Rafael Dezembro.xlsx')")
                        break
                    gest = str(r[i_g]).strip() if i_g is not None and r[i_g] is not None else ""
                    if norm(vend) == "SUPERVISOR":
                        sup_cheio = resolve_sup(gest)
                        novas_sup[(sup_cheio, str(mes))] = vals
                        continue
                    if norm(vend) in ("FILIAL", "UNIDADE", "TOTAL", "EMPRESA"):
                        novas_fil[str(mes)] = vals
                        continue
                    if norm(vend) in ignorar or casar_nome(vend, {n: n for n in ignorar}):
                        avisos.append(f"{base}: '{vend}' esta desligado (ATIVO = NAO) e foi ignorado")
                        continue
                    cd = casar_nome(vend, por_nome)
                    if cd is not None and norm(vend) != norm(reps.get(cd, novos.get(cd, ("",)))[0]):
                        avisos.append(f"{base}: '{vend}' reconhecido como {reps.get(cd, novos.get(cd, ('?',)))[0]} ({cd})")
                    if cd is None:
                        cd = "NOVO-" + re.sub(r"[^A-Z0-9]+", "-", norm(vend)).strip("-")
                        sup = resolve_sup(gest) if gest else (sup_cheio or "")
                        novos[cd] = (norm(vend), sup)
                        por_nome[norm(vend)] = cd
                    novas[(cd, str(mes))] = vals
                continue
            # ---------- modelo antigo (MES + CD.REPRESENTANTE)
            if not rows:
                continue
            head = [norm(h) if h is not None else "" for h in rows[0]]
            cods = ("CD.REPRESENTANTE", "CD REPRESENTANTE", "CODIGO")
            if "MES" not in head or not any(h in cods for h in head):
                continue
            i_mes = head.index("MES")
            i_cd = next(i for i, h in enumerate(head) if h in cods)
            ign = {"MES", "REPRESENTANTE", "SUPERVISOR", ""} | set(cods)
            for r in rows[1:]:
                if not r or i_cd >= len(r) or r[i_cd] in (None, ""):
                    continue
                mes = parse_mes(r[i_mes])
                if not mes:
                    continue
                cd = str(r[i_cd]).strip().split(".")[0]
                vals = {cat_coluna(h): num(r[j]) for j, h in enumerate(head) if h not in ign and j < len(r) and num(r[j]) is not None}
                if vals:
                    novas[(cd, str(mes))] = vals
        for (cd, mes), vals in novas.items():
            metas.setdefault(cd, {})[mes] = vals
            info.setdefault(cd, {})[mes] = {"arq": base, "data": data_arq}
        for (sup, mes), vals in novas_sup.items():
            sup_metas.setdefault(norm(sup), {})[mes] = vals
        for mes, vals in novas_fil.items():
            fil_metas[mes] = vals
        if novas or novas_sup or novas_fil:
            meses = sorted({int(m) for (_, m) in list(novas) + list(novas_sup)})
            lidos.append(f"{base} -> mes {','.join(map(str, meses))} ({'pelo nome' if origem == 'nome' else 'pela data do arquivo'}), "
                         f"{len(novas)} vendedor(es)" + (f", {len(novas_sup)} meta(s) de equipe" if novas_sup else "") + (", meta da filial" if novas_fil else ""))
    return metas, info, sup_metas, fil_metas, novos, lidos, avisos


def salvar_metas_vigentes(path, metas, info, reps, cats):
    wb = Workbook()
    ws = wb.active
    ws.title = "Metas vigentes"
    head = ["MES", "CD.REPRESENTANTE", "REPRESENTANTE", "ENVIADA EM", "ARQUIVO", FAT, POS, MIX] + cats
    ws.append(head)
    linhas = []
    for cd, porm in metas.items():
        for mes, vals in porm.items():
            linhas.append((int(mes), reps.get(cd, ("?", ""))[0], cd, vals))
    for mes, nome, cd, vals in sorted(linhas):
        i = info[cd][str(mes)]
        ws.append([f"{mes:02d}/{ANO}", cd, nome, i["data"], i["arq"]] + [vals.get(c) for c in head[5:]])
    cabecalho(ws, {"A": 10, "B": 16, "C": 42, "D": 17, "E": 34})
    wb.save(path)


# ================================================================ usuarios
def gerar_senha():
    a = string.ascii_lowercase
    return ("".join(secrets.choice(a) for _ in range(4)) + "-" + "".join(secrets.choice(string.digits) for _ in range(4))
            + "-" + "".join(secrets.choice(a) for _ in range(2)))


def carregar_usuarios(path, reps, supervisores):
    exist = []
    if os.path.exists(path):
        exist = pd.read_excel(path, sheet_name="Usuarios", dtype=str).fillna("").to_dict("records")
    by_key = {(u["PERFIL"], u["CODIGO"]): u for u in exist}
    out, novos = [], []
    senhas = {str(u.get("SENHA", "")) for u in exist}
    universal = senhas.pop() if len(senhas) == 1 and exist else None  # senha unica para todos (ex.: 0000)

    def get(perfil, codigo, nome, acesso):
        u = by_key.get((perfil, codigo))
        if u is None:
            u = {"PERFIL": perfil, "CODIGO": codigo, "NOME": nome, "SENHA": universal or gerar_senha(), "ATIVO": "SIM"}
            novos.append(nome)
        u["NOME"] = u.get("NOME") or nome
        u["ACESSO"] = acesso
        out.append(u)

    get("ADMIN", "ADMIN", "Administrador (todos)", "Todos os vendedores")
    for s in sorted(supervisores):
        get("SUPERVISOR", s, s, "Equipe de " + s)
    for cd, (nome, sup) in sorted(reps.items(), key=lambda kv: kv[1][0]):
        get("VENDEDOR", cd, nome, "Somente " + nome)
    keys = {(u["PERFIL"], u["CODIGO"]) for u in out}
    out += [u for u in exist if (u["PERFIL"], u["CODIGO"]) not in keys]

    # senhas preenchidas pelo Paulo em Senhas_Painel.xlsx (mesma pasta): sobrescrevem as atuais
    arq_s = os.path.join(os.path.dirname(path), "Senhas_Painel.xlsx")
    if os.path.exists(arq_s):
        wb_s = load_workbook(arq_s, data_only=True, read_only=True)
        ws_s = wb_s["Senhas"] if "Senhas" in wb_s.sheetnames else wb_s.worksheets[0]
        rows = list(ws_s.iter_rows(values_only=True))
        head = [norm(h) if h else "" for h in rows[0]]
        i_p = head.index("PERFIL")
        i_n = next(i for i, h in enumerate(head) if h.startswith("NOME"))
        i_c = next((i for i, h in enumerate(head) if h.startswith("CODIGO")), None)
        i_s = next(i for i, h in enumerate(head) if h.startswith("SENHA"))
        perf = {"VENDEDOR": "VENDEDOR", "SUPERVISOR": "SUPERVISOR", "ADMINISTRADOR": "ADMIN", "ADMIN": "ADMIN"}
        alteradas = 0
        for r in rows[1:]:
            if not r or r[i_s] in (None, ""):
                continue
            senha = r[i_s]
            if isinstance(senha, (int, float)):  # Excel tirou o zero da frente
                senha = str(int(senha)).zfill(4)
            senha = str(senha).strip()
            pf = perf.get(norm(r[i_p]), "")
            cod = str(r[i_c]).strip().split(".")[0] if i_c is not None and r[i_c] not in (None, "") else ""
            cand = [u for u in out if u["PERFIL"] == pf and pf == "VENDEDOR" and cod and u["CODIGO"] == cod]
            if not cand:
                cand = [u for u in out if u["PERFIL"] == pf and norm(u["NOME"]) == norm(r[i_n])]
            for u in cand[:1]:
                if u["SENHA"] != senha:
                    u["SENHA"] = senha
                    alteradas += 1
        print(f"Senhas_Painel.xlsx: {alteradas} senha(s) atualizada(s)")

    wb = Workbook()
    ws = wb.active
    ws.title = "Usuarios"
    head = ["PERFIL", "CODIGO", "NOME", "SENHA", "ATIVO", "ACESSO"]
    ws.append(head)
    for u in out:
        ws.append([u.get(h, "") for h in head])
    cabecalho(ws, {"A": 12, "B": 32, "C": 44, "D": 18, "E": 8, "F": 50})
    info = wb.create_sheet("Como usar")
    for linha in [
        "Cada linha e um login do Painel de Vendedores.",
        "SENHA: pode ser trocada aqui; vale a partir da proxima atualizacao do painel.",
        "ATIVO: coloque NAO para bloquear o acesso (ex.: vendedor desligado).",
        "PERFIL/CODIGO: nao alterar. Vendedores novos que aparecem na ACUM ganham senha automaticamente.",
        "Guarde este arquivo com cuidado: ele nao deve ser enviado aos vendedores.",
    ]:
        info.append([linha])
    info.column_dimensions["A"].width = 110
    wb.save(path)
    return out, novos


# ================================================================ cripto
def aes_enc(key, plaintext):
    iv = secrets.token_bytes(12)
    return {"iv": b64(iv), "ct": b64(AESGCM(key).encrypt(iv, plaintext, None))}


def derivar(senha, salt):
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=PBKDF2_ITER).derive(senha.encode())


# ================================================================ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--acum", required=True)
    ap.add_argument("--pasta", required=True)
    ap.add_argument("--template", required=True)
    ap.add_argument("--saida", default=None)
    ap.add_argument("--ate", default=None)
    ap.add_argument("--mtimes", default=None, help="json {arquivo: mtimeMs} com as datas reais dos arquivos de metas")
    ap.add_argument("--hoje", default=None, help="data de hoje AAAA-MM-DD (para testes do fechamento)")
    a = ap.parse_args()

    os.makedirs(os.path.join(a.pasta, "Metas"), exist_ok=True)
    regras, mix_cats, mix_min, premios, link_metas, senha_mestra, regras_txt = ler_config(os.path.join(a.pasta, f"Campanha_{ANO}.xlsx"))
    df, df_ant = carregar(a.acum, a.ate)
    hoje = dt.date.fromisoformat(a.hoje) if a.hoje else dt.date.today()
    dia_fech = premios["dia_fech"]
    mes_atual = int(df["m"].max())
    posicao = df[df["m"] == mes_atual]["DIA"].max()
    print(f"Linhas {ANO}: {len(df):,}  mes atual: {mes_atual:02d}  posicao: {posicao}  faturamento: {df['FATURAMENTO'].sum():,.2f}")

    last = df.sort_values("DIA").groupby("CD.REPRESENTANTE").last()
    reps = {cd: (r["REPRESENTANTE"], r["SUPERVISOR"]) for cd, r in last.iterrows()}
    # desligados: ATIVO = NAO no Usuarios_Painel.xlsx -> saem do painel inteiro (login, listas e totais)
    inativos, inativos_nomes = set(), set()
    arq_u = os.path.join(a.pasta, "Usuarios_Painel.xlsx")
    if os.path.exists(arq_u):
        uu = pd.read_excel(arq_u, sheet_name="Usuarios", dtype=str).fillna("")
        for _, r in uu.iterrows():
            if norm(r["ATIVO"]) in ("NAO", "N"):
                inativos.add((r["PERFIL"], r["CODIGO"]))
                if r["PERFIL"] == "VENDEDOR":
                    inativos_nomes.add(norm(r["NOME"]))
    fora = [reps[cd][0] for cd in list(reps) if ("VENDEDOR", cd) in inativos]
    reps = {cd: v for cd, v in reps.items() if ("VENDEDOR", cd) not in inativos}
    if fora:
        print(f"Desligados fora do painel ({len(fora)}):", ", ".join(sorted(fora)))
    supervisores = sorted({s for _, s in reps.values() if s})

    cats, camp_mask = aplicar_campanha(df, regras)
    criar_modelo_metas(os.path.join(a.pasta, "Metas_MODELO.xlsx"), reps, cats, min(mes_atual + 1, 12))
    mtimes = json.load(open(a.mtimes)) if a.mtimes else None
    metas, meta_info, sup_metas, fil_metas, novos, lidos, avisos = ler_metas(os.path.join(a.pasta, "Metas"), reps, mtimes, inativos_nomes)
    if novos:
        print("  vendedores da planilha de metas sem venda na ACUM (ganham login com realizado zero):",
              ", ".join(n for n, _ in novos.values()))
        reps.update(novos)
        supervisores = sorted({s for _, s in reps.values() if s})
    salvar_metas_vigentes(os.path.join(a.pasta, f"Metas_Vigentes_{ANO}.xlsx"), metas, meta_info, reps, cats)
    mes_max_meta = max([int(m) for d in metas.values() for m in d] + [0])
    print("Arquivos de metas lidos:", "nenhum" if not lidos else "")
    for l in lidos:
        print("  ", l)
    for w in avisos:
        print("  aviso:", w)
    conhecidas = set(cats) | {FAT, POS, MIX}
    desconhecidas = {c for d in metas.values() for mm in d.values() for c in mm} - conhecidas
    if desconhecidas:
        print("  aviso: metas de categorias sem regra no de-para:", ", ".join(sorted(desconhecidas)))

    rep_keys, rep_blobs = {}, {}
    todas_cats = [FAT] + cats + [POS, MIX]
    grupos = dict(tuple(df.groupby("CD.REPRESENTANTE")))
    _, mask_ant = aplicar_campanha(df_ant, regras) if len(df_ant) else (None, {c: pd.Series(dtype=bool) for c in cats})
    grupos_ant = dict(tuple(df_ant.groupby("CD.REPRESENTANTE"))) if len(df_ant) else {}
    vend_all = pd.concat([df_ant[~df_ant["dev"]][["CD.CLIENTE", "DIA"]], df[~df["dev"]][["CD.CLIENTE", "DIA"]]])
    primeira_empresa = vend_all.groupby("CD.CLIENTE")["DIA"].min().to_dict()
    dados = {}
    for cd in reps:
        nome, sup = reps[cd]
        d = dados_rep(grupos[cd], cats, camp_mask, mix_cats, mix_min) if cd in grupos else dados_vazios(cats)
        if cd in grupos:
            d.update(EX.extras_rep(grupos[cd], grupos_ant.get(cd), d["clis"], cats, camp_mask, mask_ant, primeira_empresa))
        else:
            d.update({"ant": {"fat": [0.0] * 12, "pos": [0] * 12, "camp": {c: [0.0] * 12 for c in cats}}, "cli25": [],
                      "comis": [0.0] * 12, "campDev": {c: [0.0] * 12 for c in cats}, "devol": [], "compras": [], "prim": []})
        pm = {}
        for m in range(1, 13):
            for c in todas_cats:
                p = premio_para(premios, cd, m, c)
                if p:
                    pm.setdefault(str(m), {})[c] = p
        d.update({"cd": cd, "nome": nome, "sup": sup, "metas": metas.get(cd, {}), "metaInfo": meta_info.get(cd, {}), "metaSup": sup_metas.get(norm(sup), {}), "metaFil": fil_metas, "premios": pm})
        dados[cd] = d
    # sugestoes de produto por cliente
    sug = EX.sugestoes(df, cats, camp_mask, mes_atual)
    for cd, d in dados.items():
        d["sug"] = [[i, sug[c[0]]] for i, c in enumerate(d["clis"]) if c[0] in sug]
    # fechamento do mes (congela numeros) e ranking
    criados, usados = EX.aplicar_fechamento(a.pasta, dados, metas, hoje, dia_fech)
    if criados:
        print("Fechamento criado para o(s) mes(es):", criados)
    if usados:
        print("Meses fechados (numeros congelados):", usados)
    rk = EX.ranking(dados, metas, lambda cd, m, c: premio_para(premios, cd, m, c), todas_cats, premios["teto_total"])
    for cd, d in dados.items():
        d["rank"] = rk.get(cd, {})
    for cd, d in dados.items():
        key = secrets.token_bytes(32)
        rep_keys[cd] = key
        rep_blobs[cd] = aes_enc(key, gzip.compress(json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode(), 9))
    # area do administrador: rentabilidade + conferencia das metas
    conf = EX.conferencia(metas, meta_info, sup_metas, fil_metas, reps, dados, avisos, cats, mes_atual)
    with open(os.path.join(a.pasta, "Metas", "_CONFERENCIA_METAS.txt"), "w", encoding="utf-8") as f:
        f.write(f"Conferencia das planilhas de metas - gerado em {dt.datetime.now():%d/%m/%Y %H:%M}\n\n")
        for l in lidos:
            f.write(f"LIDO     {l}\n")
        for t, l in conf:
            f.write(f"{t:8s} {l}\n")
    adm_key = secrets.token_bytes(32)
    adm = {"rent": EX.rentabilidade(df, reps), "conf": conf, "lidos": lidos}
    adm_blob = aes_enc(adm_key, gzip.compress(json.dumps(adm, ensure_ascii=False, separators=(",", ":")).encode(), 9))

    usuarios, novos = carregar_usuarios(os.path.join(a.pasta, "Usuarios_Painel.xlsx"), reps, supervisores)
    if novos:
        print("Novos logins criados:", len(novos))
    users_out = []
    for i, u in enumerate(usuarios):
        if str(u.get("ATIVO", "SIM")).strip().upper() in ("NAO", "NÃO", "N"):
            continue
        if u["PERFIL"] == "ADMIN":
            acesso = list(reps.keys())
        elif u["PERFIL"] == "SUPERVISOR":
            acesso = [cd for cd, (n, s) in reps.items() if s == u["CODIGO"] or n == u["CODIGO"]]
        else:
            acesso = [u["CODIGO"]] if u["CODIGO"] in reps else []
        if not acesso:
            continue
        salt = secrets.token_bytes(16)
        payload = {"nome": u["NOME"], "perfil": u["PERFIL"], "keys": {cd: b64(rep_keys[cd]) for cd in acesso}}
        if u["PERFIL"] == "ADMIN":
            payload["adm"] = b64(adm_key)
        plain = json.dumps(payload, ensure_ascii=False).encode()
        blob = aes_enc(derivar(u["SENHA"], salt), plain)
        if senha_mestra and senha_mestra != u["SENHA"]:  # senha mestra: abre qualquer login
            salt2 = secrets.token_bytes(16)
            alt = aes_enc(derivar(senha_mestra, salt2), plain)
            alt["salt"] = b64(salt2)
            blob["alt"] = alt
        blob.update({"id": f"u{i}", "label": u["NOME"] + (" (equipe)" if u["PERFIL"] == "SUPERVISOR" else ""),
                     "perfil": u["PERFIL"], "salt": b64(salt)})
        users_out.append(blob)
    ordem = {"VENDEDOR": 0, "SUPERVISOR": 1, "ADMIN": 2}
    users_out.sort(key=lambda u: (ordem[u["perfil"]], u["label"]))

    pacote = {"versao": 2, "ano": ANO, "iter": PBKDF2_ITER, "gerado": dt.datetime.now().strftime("%d/%m/%Y %H:%M"),
              "mesAtual": mes_atual, "mesMax": max(mes_atual, mes_max_meta), "posicao": posicao, "tetoTotal": premios["teto_total"],
              "campanha": {str(m): {"pesos": sorted([{"cat": p["cat"], "rotulo": p["rotulo"], "sub": p["sub"], "peso": p["peso"]}
                                                       for p in pesos_do_mes(premios["pesos"], m).values()], key=lambda x: -x["peso"]),
                                    "regras": [{"titulo": r["titulo"], "texto": r["texto"]} for r in regras_txt if r["mes"] in (None, m)]}
                            for m in range(1, 13)}, "cats": cats, "mixMin": mix_min, "linkMetas": link_metas,
              "users": users_out, "reps": rep_blobs, "adm": adm_blob, "hoje": hoje.isoformat()}
    html = open(a.template, encoding="utf-8").read()
    html = html.replace("/*__DADOS__*/null", json.dumps(pacote, separators=(",", ":")).replace("<", "\\u003c"))
    saida = a.saida or os.path.join(a.pasta, "Painel_Vendedores.html")
    with open(saida, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Painel gerado: {saida} ({os.path.getsize(saida)/1e6:.1f} MB), {len(users_out)} logins")


if __name__ == "__main__":
    main()
