#!/usr/bin/env python3
"""Gerador Dashboard Lançamento Gratuito v3 — leads = Action FB Pixel Complete Registration (Offsite Conversion)
   v3: suporta múltiplos LANCAMENTO_CODS (lista) em vez de um único código.
       - [] ou ["" ] -> comportamento "ver tudo" (sem filtro, sem botões extras)
       - 1 código     -> comportamento idêntico à versão anterior (1 botão + "Tudo")
       - N códigos    -> N botões + "Tudo", cada um filtra como "contém" no nome da campanha
       Se uma campanha bater em mais de um código, ela aparece em TODOS os códigos que bateram.

       Cada item de LANCAMENTO_CODS pode ser:
       - uma string única, ex: "CTP01"            -> botão mostra "CTP01" e busca "contém CTP01"
       - uma tupla (label, termo_busca), ex:
         ("CTP01", "21FEB26")                     -> botão mostra "CTP01" mas busca "contém 21FEB26"
       Isso permite nomear os botões de forma curta/amigável mesmo quando o nome real
       da campanha no Meta Ads é longo ou segue outra convenção.
"""

import pandas as pd, json, re, hashlib, requests
from datetime import date
from pathlib import Path

# ══════════════════════════════════════════════════════
# CONFIG
# ══════════════════════════════════════════════════════

SHEET_ID         = "1aoaYI0MwB8VFy9h2-C8BJEV1H3BTohRDJ68NT0lFt5g"
TEMPLATE_FILE    = "dashboard_lancamento_gratuito.html"
OUTPUT_FILE      = "index.html"

NOME_CLIENTE     = "Oliver"
LOGO_LETRA       = "OV"
COR_ACENTO       = "#800080"

# VIP Club DEZ26 (captação 16/12 a 25/12/2026, evento 26/12) — único código ativo.
# A Black (BLACK26) ficou como backup estático em black26.html; lançamentos anteriores
# (CTPSEPT26 -> CTPSEPT2026.html, BLACK 2025 -> black2025.html) também.
# Nomenclatura nova (FT v2.1): o código VIPDEZ26 aparece no nome da campanha; ações = ENG/ESP/PT-VIPDEZ26-CAPTACAO.
LANCAMENTO_CODS  = [
    ("VIPDEZ26", "VIPDEZ26"),
]

# ══ GALERIA DE CRIATIVOS (Google Drive) ═══════════════
# Aba "Criativos" da planilha: IDIOMA | Código | Link
# Cruza com o nome do anúncio no Meta Ads para exibir a arte/vídeo direto do
# Drive (sem baixar/armazenar nada localmente) — resolve o storage cheio e
# permite assistir o vídeo clicando no próprio card.
USAR_CRIATIVOS   = True

# País (2º token do nome da campanha, ex: FTF-USA-...) -> IDIOMA da aba Criativos
IDIOMA_POR_PAIS = {
    "USA": "ENG", "EUR": "ENG", "IND": "ENG", "ASIA": "ENG", "SOUTH_AFRICA": "ENG",
    "BRA": "PT", "POR": "PT",
    "LATAM": "ESP", "ESPANHA": "ESP", "ESP": "ESP",
    "ENG": "ENG",   # campanhas de venda: o 2o token e a lingua, nao o pais
}

# ══ META DE INVESTIMENTO POR REGIÃO ═══════════════════
# Editar aqui a cada lançamento novo (datas, meta total e distribuição por
# região). O card "Meta de Investimento" aparece ao lado do funil, com uma
# barra por região + comparação "% do período decorrido" x "% já investido".
# "pais" = 2º token do nome da campanha (ex: FTF-USA-... -> "USA").
# ══ AÇÕES DENTRO DO LANÇAMENTO ════════════════════════
# Mostra um card por ação (investimento, leads, CPL...) com filtro clicável.
# A ação é lida do nome da campanha: bloco logo depois do código do lançamento.
# Ex.: FTF-USA-BLACK26-AFILTER-CAPT-COLD-IMG -> AFILTER. Nenhuma lista a manter:
# ação nova que subir com essa nomenclatura aparece sozinha.
USAR_ACOES = True
# Ação em destaque (card grande no topo e primeira linha da tabela). "" = sem destaque.
ACAO_PRINCIPAL = "CAPTACAO"

USAR_META_INVESTIMENTO = True
META_INVEST_DATA_INICIO = "2026-12-16"
META_INVEST_DATA_FIM    = "2026-12-25"
META_INVEST_TOTAL       = 5000
# 26/11: orçamento total US$ 83k (Meta), vendas pós-live até 30/11. Países = 100% (meta = o que já investiram, captação encerrada);
# "Vendas e remarketing (pós-live)" fica com o restante até os 83k (meta = TOTAL - gasto dos países).
# CPL projetado = CPL de setembro + 20%; leads projetados = verba / CPL projetado.
# Marcos na barra total (0 a META_INVEST_TOTAL). Fim de outubro = US$ 31,5k (tabela de verba por periodo).
META_INVEST_MARCOS = []
META_INVEST_REGIOES = [
    # (filtro, valor, label_exibido, meta_em_dolar, leads_projetados)
    # VIP Club DEZ26: US$ 5.000 = 70% EUA, 10% Europa, 10% Brasil, 10% LATAM.
    # País = token de país no nome da campanha (USA/EUR/BRA/LATAM); sem token, vem da língua (ENG->USA, PT->BRA, ESP->LATAM).
    ("pais", "USA",   "EUA (ENG)",    3500, None),
    ("pais", "EUR",   "Europa (ENG)",  500, None),
    ("pais", "BRA",   "Brasil (PT)",   500, None),
    ("pais", "LATAM", "LATAM (ESP)",   500, None),
]


_PAISES = ["SOUTH_AFRICA","SOUTHAFRICA","SUDAFRICA","USA","EUR","EUROPA","EUROPE","BRA","BRASIL","IFTBRA01","LATAM","ASIA","IND","INDIA","EUR_BLOQUE_PRINCIPAL"]
_PAIS_ALIAS = {"EUROPA":"EUR","EUROPE":"EUR","BRASIL":"BRA","IFTBRA01":"BRA","SOUTHAFRICA":"SOUTH_AFRICA","SUDAFRICA":"SOUTH_AFRICA","INDIA":"IND","EUR_BLOQUE_PRINCIPAL":"EUR"}
_LINGUA_PAIS = {"ENG":"USA","EN":"USA","PT":"BRA","POR":"BRA","ESP":"LATAM","ES":"LATAM"}
def pais_da_campanha(nome):
    """País da campanha: 1º token de país no nome; sem país, deduz pela língua."""
    toks = str(nome).upper().replace("_"," ").split("-")
    toks = [t.strip().replace(" ","_") for t in toks]
    for t in toks:
        if t in _PAISES: return _PAIS_ALIAS.get(t,t)
    if toks[0] == "FT":   # nomenclatura v2.1; na antiga (FTF-ESP-...) o 2º bloco já é a região
        for t in toks:
            if t in _LINGUA_PAIS: return _LINGUA_PAIS[t]
    r = toks[1] if len(toks)>1 else ""
    # sem país no nome (FTF-C02-..., FTF-BLACKJUL26-RETARGETING): não é região
    return "GERAL" if re.search(r"\d", r) or r in ("LEADS","SWING") else r

USAR_PESQUISA    = False
USAR_VENDAS      = False

# ══ MOEDA ══════════════════════════════════════════════
MOEDA            = "USD"

# Metas do funil
CPL_BOM          = 10.0
CPL_MEDIO        = 13.0
CTR_BOM          = 1.2
CTR_MEDIO        = 1.0
CR_BOM           = 66.0
CR_MEDIO         = 60.0
TX_CONV_BOM      = 25.0
TX_CONV_MEDIO    = 18.0
CPM_BOM          = 5.0
CPM_MEDIO        = 12.0

MOEDA_MAP = {
    "BRL": {"simbolo": "R$", "label": "Real (R$)"},
    "USD": {"simbolo": "$",  "label": "Dólar ($)"},
    "EUR": {"simbolo": "€",  "label": "Euro (€)"},
}
_moeda_cfg = MOEDA_MAP.get(MOEDA, MOEDA_MAP["BRL"])
MOEDA_SIMBOLO = _moeda_cfg["simbolo"]
MOEDA_LABEL   = _moeda_cfg["label"]

# Normaliza LANCAMENTO_CODS: aceita strings simples ou tuplas (label, termo_busca).
# _LCT_PAIRS guarda sempre (label, termo_busca); LANCAMENTO_CODS vira a lista de labels
# (é o que é usado como nome do grupo/botão em todo o resto do código).
def _normaliza_lancamento(item):
    if isinstance(item, (tuple, list)) and len(item) == 2:
        label, termo = item
    else:
        label = termo = item
    return (str(label).strip(), str(termo).strip())

_LCT_PAIRS = [_normaliza_lancamento(c) for c in LANCAMENTO_CODS if c and (c[0] if isinstance(c,(tuple,list)) else c)]
_LCT_PAIRS = [(label, termo) for label, termo in _LCT_PAIRS if label and termo]
LANCAMENTO_CODS = [label for label, termo in _LCT_PAIRS]
_LCT_TERMO_POR_LABEL = {label: termo for label, termo in _LCT_PAIRS}

# ══════════════════════════════════════════════════════
def sheet_url(t): return f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv&sheet={t}"
URL_META = sheet_url("meta-ads")
URL_PES  = sheet_url("Pesquisa")
URL_GA   = sheet_url("breakdown-gender-age")
URL_PT   = sheet_url("breakdown-platform")
URL_HOTMART = sheet_url("hotmart")
URL_CRIATIVOS = sheet_url("Criativos")

def to_num(s):
    if pd.api.types.is_numeric_dtype(s): return s.fillna(0)
    clean = s.astype(str).str.strip().str.replace("R$","",regex=False).str.replace("$","",regex=False).str.replace("€","",regex=False).str.strip()
    # Decide o formato VALOR A VALOR: o Stract às vezes grava a mesma coluna com vírgula
    # decimal ("0,0829") e ponto decimal ("1.0285") misturados (16/12/2026: gênero/idade
    # inflado 100x). Com vírgula: ponto = milhar; sem vírgula: ponto = decimal.
    tem_virg = clean.str.contains(",", regex=False)
    clean = clean.where(~tem_virg, clean.str.replace(".","",regex=False).str.replace(",",".",regex=False))
    return pd.to_numeric(clean, errors="coerce").fillna(0)

def safe(v):
    if v is None or (isinstance(v,float) and pd.isna(v)): return None
    return round(float(v),2) if float(v)!=0 else None

def download_thumb(url, d):
    # Sem baixar nada: usa a URL do thumbnail do Meta direto (o gerador roda 4x/dia).
    if not url or str(url)=="nan": return ""
    return str(url)

_DRIVE_ID_RE = re.compile(r"/d/([a-zA-Z0-9_-]+)")

def _drive_id(link):
    if not isinstance(link, str): return None
    m = _DRIVE_ID_RE.search(link)
    return m.group(1) if m else None

# Codigo na planilha: BL01_IMG01CAPTFEED / BL01_VC1CAPTSTORY / BL01_VC4CAPTREEL...
# Bloco "BL01" -> chave "01"; acao nomeada (ex: AFILTER) -> chave "AFILTER". Sufixo opcional
# _EN/_ES/_PT indica o idioma (usado se a coluna IDIOMA estiver vazia).
_CRIT_COD_RE = re.compile(r"^(?:BL(\d{2})|([A-Z][A-Z0-9]*))_(IMG|VC|VD)(\d+)CAPT([A-Z]+)(?:_(EN|ES|PT))?$")
_LANG_SUFIXO = {"EN":"ENG","ES":"ESP","PT":"PT"}
# Venda (campanha por lingua): IMG01VENDAFEED_EN, VD01VENDASTORY_PT. Video multi-idioma pode ter
# IDIOMA = ALL (ou o mesmo link nas 3 linguas); a busca tenta a lingua da campanha e depois ALL.
_VENDA_RE = re.compile(r"^(IMG|VD)(\d+)VENDA(FEED|STORY)(?:_(EN|ES|PT))?$")

def load_criativos():
    """Le a aba Criativos e monta 2 dicionarios de cruzamento:
       - img: (idioma, bl, num, sufixo) -> drive_id   [varia por idioma/pais e por sufixo FEED/STORY]
       - vid: (bl, num_VC)               -> drive_id   [SEM idioma: o cliente confirmou que o
         mesmo vídeo roda para todos os países. O "num" aqui é o número VC da planilha, não o
         VD do anúncio — a correspondência VD->VC não é 1:1, é feita à parte em VD_PARA_VC]
    """
    print("  Lendo Criativos...")
    img, vid = {}, {}
    try:
        df = pd.read_csv(URL_CRIATIVOS)
    except Exception as e:
        print(f"     (falha ao ler aba Criativos: {e})")
        return img, vid
    df.columns = [str(c).strip() for c in df.columns]
    n_ok = 0
    for _, r in df.iterrows():
        idioma = str(r.get("IDIOMA", "")).strip().upper()
        cod = str(r.get("Codigo", r.get("Código", ""))).strip().upper()
        link = r.get("Link", "")
        did = _drive_id(link)
        if not did: continue
        mv_ = _VENDA_RE.match(cod)
        if mv_:
            kind_, num_s_, suf_, lang_ = mv_.groups()
            idi_ = idioma or (_LANG_SUFIXO[lang_] if lang_ else "ALL")
            if idi_ == "ALL" and kind_ == "IMG": continue  # imagem precisa de idioma
            if kind_ == "IMG": img[(idi_, "VENDA", int(num_s_), suf_)] = did
            else: vid[("VENDA", int(num_s_), idi_)] = did
            n_ok += 1
            continue
        m = _CRIT_COD_RE.match(cod)
        if not m: continue
        bl_num, acao, kind, num_s, suf, lang_suf = m.groups()
        bl = bl_num or acao
        if not idioma and lang_suf: idioma = _LANG_SUFIXO[lang_suf]
        num = int(num_s)  # desconsidera zeros a esquerda (01 == 1)
        if kind == "IMG":
            img[(idioma, bl, num, suf)] = did
        else:  # VC — sem idioma na chave, primeiro que aparecer vale
            vid.setdefault((bl, num), did)
        n_ok += 1
    print(f"     {n_ok} criativos carregados ({len(img)} imagens, {len(vid)} videos)")
    return img, vid

_AD_IMG_RE = re.compile(r"^(?:BL(\d{2})|([A-Z][A-Z0-9]*))_IMG(\d+)CAPT([A-Z]+)(?:_(EN|ES|PT))?$")
_AD_VID_RE = re.compile(r"^VD(\d+)CAPT(\w+)$")
_AD_VCN_RE = re.compile(r"^(?:BL(\d{2})|([A-Z][A-Z0-9]*))_(?:VC|VD)(\d+)CAPT([A-Z]+)$")
_BL_RE     = re.compile(r"BL(\d{2})\b")

# Correspondência VD (nome do anúncio) -> VC (código na aba Criativos), confirmada pelo
# cliente — NÃO é 1:1 pelo número. Vale para o bloco BL01, único com vídeo até agora.
# Se surgir vídeo em outro BL (02, 03...) com correspondência diferente, adicionar aqui.
VD_PARA_VC = {
    "01": {1: 1, 2: 4, 3: 5, 4: 6, 5: 7, 6: 8, 7: 9},
}

def criativo_do_anuncio(campaign, adset, ad, crit_img, crit_vid):
    """Retorna (drive_id, is_video) para um anuncio, ou (None, False) se nao cadastrado."""
    campaign = str(campaign); ad_name = str(ad).strip().upper()
    pais = pais_da_campanha(campaign) or None
    idioma = IDIOMA_POR_PAIS.get(pais)

    # venda (ex: VD01VENDAFEED_EN, IMG01VENDASTORY_PT): lingua do sufixo, senao a da campanha
    mva = _VENDA_RE.match(ad_name)
    if mva:
        kind_, num_s_, suf_, lang_ = mva.groups()
        idi_ = _LANG_SUFIXO[lang_] if lang_ else idioma
        if kind_ == "IMG":
            return (crit_img.get((idi_, "VENDA", int(num_s_), suf_)) if idi_ else None), False
        return (crit_vid.get(("VENDA", int(num_s_), idi_)) or crit_vid.get(("VENDA", int(num_s_), "ALL"))), True

    # video com nome de acao (ex: LIVE21NOV_VC9CAPTFEED): sem idioma, chave (acao, numero VC)
    mv = _AD_VCN_RE.match(ad_name)
    if mv:
        bl_num, acao, vc_s, _suf = mv.groups()
        return crit_vid.get((bl_num or acao, int(vc_s))), True

    if not idioma: return None, False

    m = _AD_IMG_RE.match(ad_name)
    if m:
        bl_num, acao, num_s, suf, lang_suf = m.groups()
        if lang_suf: idioma = _LANG_SUFIXO[lang_suf]  # idioma explicito no nome do anuncio vence o pais
        return crit_img.get((idioma, bl_num or acao, int(num_s), suf)), False

    m = _AD_VID_RE.match(ad_name)
    if m:
        vd_num = int(m.group(1))
        mb = _BL_RE.search(campaign.upper()) or _BL_RE.search(str(adset).upper())
        # Campanha/conjunto sem "BL0X" no nome (ex.: FTF-BRA-CTPSEPT26-CAPT-COLD): se só
        # existe um bloco com vídeo mapeado, é ele
        if mb: bl = mb.group(1)
        elif len(VD_PARA_VC) == 1: bl = next(iter(VD_PARA_VC))
        else: return None, True
        vc_num = VD_PARA_VC.get(bl, {}).get(vd_num)
        if vc_num is None: return None, True
        return crit_vid.get((bl, vc_num)), True

    return None, False

def matched_codes(campaign_name):
    """Retorna a lista de labels de LANCAMENTO_CODS cujo termo de busca aparece (case-insensitive)
    no nome da campanha. Ex: se ("CTP01","21FEB26") está configurado e o nome da campanha
    contém "21FEB26", retorna ["CTP01"] (o label, não o termo de busca)."""
    if not _LCT_PAIRS:
        return []
    name = str(campaign_name).lower()
    # termo aceita alternativas separadas por "|" (ex.: "SWING02-JUN26|SWING02")
    return [label for label, termo in _LCT_PAIRS if any(t.lower() in name for t in termo.split("|"))]

# Grupos de filtro que vão existir no dashboard: cada código + "all".
# Se LANCAMENTO_CODS estiver vazio, o único grupo é "all" (comportamento "ver tudo").
def filter_groups():
    return list(LANCAMENTO_CODS) + ["all"]

# ══ META ADS ══════════════════════════════════════════
def load_meta():
    print("  Lendo meta-ads...")
    df=pd.read_csv(URL_META)
    df=df.rename(columns={
        "Date":"date","Campaign Name":"campaign","Adset Name":"adset",
        "Ad Name":"ad","Thumbnail URL":"thumb","Status":"status",
        "Spend (Cost, Amount Spent)":"spend",
        "Impressions":"impressions",
        "Action Link Clicks":"link_clicks",
        "Action Landing Page View":"page_view",
        # ← leads = Action FB Pixel Complete Registration (Offsite Conversion)
        "Action FB Pixel Complete Registration (Offsite Conversion)":"leads"
    })
    df["date"]=pd.to_datetime(df["date"],errors="coerce")
    for c in ["spend","impressions","link_clicks","page_view","leads"]:
        if c in df.columns: df[c]=to_num(df[c])
    if "status" in df.columns:
        df["status"]=df["status"].astype(str).str.strip().str.upper()
    # ← MUDANÇA: cada linha agora carrega a lista de códigos que ela atende.
    df["lct_codes"]=df["campaign"].apply(matched_codes)
    df=df.dropna(subset=["date"])
    print(f"     {len(df)} linhas | {df['date'].min().date()} → {df['date'].max().date()}")
    return df

def subset_for_group(df, grupo):
    """Retorna o subconjunto do df pertencente a um grupo de filtro ('all' ou um código)."""
    if grupo == "all":
        return df
    return df[df["lct_codes"].apply(lambda codes: grupo in codes)]

def build_meta_investimento(df_meta):
    """Cruza o gasto/leads reais com as metas de META_INVEST_REGIOES (mercados por pais no
    nome da campanha + retargeting/YouTube por trecho do nome) e calcula o ritmo
    (% do periodo decorrido x % ja investido)."""
    if not USAR_META_INVESTIMENTO:
        return None
    grupo = LANCAMENTO_CODS[0] if LANCAMENTO_CODS else "all"
    subset = subset_for_group(df_meta, grupo)
    camp = subset["campaign"].astype(str).str.upper()
    pais_series = camp.apply(pais_da_campanha)
    eh_extra = camp.str.contains(r"YOUTUBE|RMKT(?!CAPT)|RETARGET|BLACK26-VENDA")

    regioes = []
    for filtro, valor, label, meta, leads_proj in META_INVEST_REGIOES:
        if filtro == "pais":
            mask = pais_series.isin(valor.split("|")) & ~eh_extra
        else:
            mask = camp.str.contains(valor)
        gasto = round(float(subset.loc[mask, "spend"].sum()), 2)
        leads = int(subset.loc[mask, "leads"].sum()) if "leads" in subset.columns else 0
        if meta == "GASTO":          # captação encerrada: meta = o que já foi investido (100%)
            meta = gasto
        regioes.append({
            "pais": valor, "label": label, "meta": meta,
            "pct_meta": round(meta/META_INVEST_TOTAL*100, 1) if META_INVEST_TOTAL and meta != "RESTO" else None,
            "gasto": gasto,
            "pct_atingido": round(gasto/meta*100, 1) if meta and meta != "RESTO" else None,
            "leads": leads, "leads_proj": leads_proj,
        })
    resto = round(META_INVEST_TOTAL - sum(r["gasto"] for r in regioes if r["meta"] != "RESTO"), 2)
    for r in regioes:
        if r["meta"] == "RESTO":
            r["meta"] = resto
            r["pct_atingido"] = round(r["gasto"]/resto*100, 1) if resto else None
            r["pct_meta"] = round(resto/META_INVEST_TOTAL*100, 1) if META_INVEST_TOTAL else None
    total_gasto = round(float(subset["spend"].sum()), 2)

    di = pd.Timestamp(META_INVEST_DATA_INICIO)
    dfim = pd.Timestamp(META_INVEST_DATA_FIM)
    hoje = pd.Timestamp(date.today())
    dias_totais = (dfim - di).days + 1
    dias_passados = max(0, min(dias_totais, (hoje - di).days + 1))

    return {
        "total_meta": META_INVEST_TOTAL,
        "total_gasto": total_gasto,
        "pct_investido": round(total_gasto/META_INVEST_TOTAL*100, 1) if META_INVEST_TOTAL else None,
        "data_inicio": META_INVEST_DATA_INICIO,
        "data_fim": META_INVEST_DATA_FIM,
        "dias_totais": dias_totais,
        "dias_passados": dias_passados,
        "pct_tempo": round(dias_passados/dias_totais*100, 1) if dias_totais else None,
        "regioes": regioes,
        "marcos": [{"label": l, "data": d, "meta": m} for l, d, m in META_INVEST_MARCOS],
    }

def calc_kpis(p):
    sp=float(p["spend"].sum()); imp=float(p["impressions"].sum())
    lc=float(p["link_clicks"].sum()); pv=float(p["page_view"].sum())
    ld=float(p["leads"].sum())
    return {
        "spend":round(sp,2),"impressions":int(imp),"link_clicks":int(lc),
        "page_view":int(pv),"leads":int(ld),
        "ctr":   round(lc/imp*100,2) if imp>0 else None,
        "connect_rate":round(pv/lc*100,2) if lc>0 else None,
        "tx_conv":round(ld/pv*100,2) if pv>0 else None,
        "cpl":   round(sp/ld,2) if ld>0 else None,
        "cpm":   round(sp/imp*1000,2) if imp>0 else None
    }

def meta_kpis(df):
    # ← MUDANÇA: um KPI set por grupo (cada código + "all")
    return {g: calc_kpis(subset_for_group(df, g)) for g in filter_groups()}

def build_daily(p):
    agg=p.groupby("date").agg(
        spend=("spend","sum"),impressions=("impressions","sum"),
        link_clicks=("link_clicks","sum"),page_view=("page_view","sum"),
        leads=("leads","sum")
    ).reset_index().sort_values("date")
    out={k:[] for k in ["days","spend","impressions","link_clicks","page_view","leads","ctr","connect_rate","tx_conv","cpl","cpm"]}
    for _,r in agg.iterrows():
        sp=float(r["spend"]); imp=float(r["impressions"]); lc=float(r["link_clicks"])
        pv=float(r["page_view"]); ld=float(r["leads"])
        out["days"].append(r["date"].strftime("%d/%m/%y"))
        out["spend"].append(round(sp,2)); out["impressions"].append(int(imp))
        out["link_clicks"].append(int(lc)); out["page_view"].append(int(pv))
        out["leads"].append(int(ld))
        out["ctr"].append(round(lc/imp*100,2) if imp>0 else None)
        out["connect_rate"].append(round(pv/lc*100,2) if lc>0 else None)
        out["tx_conv"].append(round(ld/pv*100,2) if pv>0 else None)
        out["cpl"].append(round(sp/ld,2) if ld>0 else None)
        out["cpm"].append(round(sp/imp*1000,2) if imp>0 else None)
    return out

def meta_daily(df):
    # ← MUDANÇA: série diária por grupo (cada código + "all")
    return {g: build_daily(subset_for_group(df, g)) for g in filter_groups()}

def meta_daily_camps(df):
    # ← MUDANÇA: por grupo, diário por campanha
    result={}
    for g in filter_groups():
        subset=subset_for_group(df, g)
        result[g]={camp: build_daily(subset[subset["campaign"]==camp]) for camp in subset["campaign"].unique()}
    return result

def meta_raw(df):
    rows=[]
    # ← MUDANÇA: explode por código batido, mantendo também uma marca "all"-only por linha
    agg=df.groupby(["date","campaign","adset"]).agg(
        spend=("spend","sum"),leads=("leads","sum"),
        impressions=("impressions","sum"),link_clicks=("link_clicks","sum"),
        page_view=("page_view","sum")
    ).reset_index()
    # recupera lct_codes por (date,campaign,adset) — todas as linhas do grupo têm o mesmo lct_codes
    codes_map = df.groupby(["date","campaign","adset"])["lct_codes"].first()
    for _,r in agg.iterrows():
        key=(r["date"],r["campaign"],r["adset"])
        codes = codes_map.get(key, [])
        rows.append({
            "d":r["date"].strftime("%d/%m/%y"),"c":str(r["campaign"]),"a":str(r["adset"]),
            "codes":codes,"sp":round(float(r["spend"]),2),
            "ld":int(r["leads"]),"imp":int(r["impressions"]),
            "lc":int(r["link_clicks"]),"pv":int(r["page_view"])
        })
    return rows

_STATUS_PRIORITY=["ACTIVE","WITH_ISSUES","PAUSED","ADSET_PAUSED","CAMPAIGN_PAUSED","ARCHIVED"]

def _pick_status(group):
    if "status" not in group.columns or group.empty: return ""
    g=group.dropna(subset=["date"])
    if g.empty: return ""
    max_date=g["date"].max()
    latest=g[g["date"]==max_date]
    statuses=set(latest["status"].astype(str).str.upper())
    for s in _STATUS_PRIORITY:
        if s in statuses: return s
    return str(latest["status"].iloc[0])

def build_status_maps(df):
    camp_status={}; adset_status={}; ad_status={}
    if "status" not in df.columns: return camp_status, adset_status, ad_status
    for camp,g in df.groupby("campaign"):
        camp_status[str(camp)]=_pick_status(g)
        for adset,g2 in g.groupby("adset"):
            adset_status[(str(camp),str(adset))]=_pick_status(g2)
            for ad,g3 in g2.groupby("ad"):
                ad_status[(str(camp),str(adset),str(ad))]=_pick_status(g3)
    return camp_status, adset_status, ad_status

def meta_tables_period(df, p, img_dir, camp_status=None, adset_status=None, ad_status=None, crit_img=None, crit_vid=None):
    camp_status=camp_status or {}; adset_status=adset_status or {}; ad_status=ad_status or {}
    def ag(sub,cols): return sub.groupby(cols).agg(spend=("spend","sum"),impressions=("impressions","sum"),link_clicks=("link_clicks","sum"),page_view=("page_view","sum"),leads=("leads","sum")).reset_index()

    def calc_row(r):
        sp=round(float(r["spend"]),2); imp=int(r["impressions"]); lc=int(r["link_clicks"])
        pv=int(r["page_view"]); ld=int(r["leads"])
        return {"spend":sp,"imp":imp,"lc":lc,"pv":pv,"ld":ld,
            "ctr":round(lc/imp*100,2) if imp>0 else None,
            "cr":round(pv/lc*100,2) if lc>0 else None,
            "tx_cv":round(ld/pv*100,2) if pv>0 else None,
            "cpl":round(sp/ld,2) if ld>0 else None,
            "cpm":round(sp/imp*1000,2) if imp>0 else None}

    camps_agg=ag(p,"campaign")
    camps=[{"n":str(r["campaign"]),"status":camp_status.get(str(r["campaign"]),""),**calc_row(r)} for _,r in camps_agg.sort_values("leads",ascending=False).iterrows()]

    adsets_agg=ag(p,["campaign","adset"])
    adsets=[{"n":str(r["adset"]),"camp":str(r["campaign"]),
             "status":adset_status.get((str(r["campaign"]),str(r["adset"])),""),
             **calc_row(r)} for _,r in adsets_agg.sort_values("leads",ascending=False).iterrows()]

    crit_img = crit_img or {}; crit_vid = crit_vid or {}

    # Cruzamento com a galeria de criativos (Drive) por (ad,adset,campaign) — sem
    # baixar nada. Só cai no download do thumbnail do Meta quando o criativo não
    # está cadastrado na aba Criativos (fallback combinado com o cliente).
    ad_keys = p[["ad","adset","campaign"]].drop_duplicates()
    crit_map = {}
    for _,r in ad_keys.iterrows():
        k=(str(r["ad"]),str(r["adset"]),str(r["campaign"]))
        did, is_video = criativo_do_anuncio(r["campaign"], r["adset"], r["ad"], crit_img, crit_vid)
        crit_map[k] = (did, is_video)

    df_full_thumb=df[df["thumb"].notna()&(df["thumb"].astype(str)!="nan")] if "thumb" in df.columns else pd.DataFrame()
    thumb_map={}
    for _,r in df_full_thumb.iterrows():
        k=(str(r["ad"]),str(r["adset"]),str(r["campaign"]))
        if k in thumb_map: continue
        did,_=crit_map.get(k,(None,False))
        if did: continue  # já tem no Drive, não precisa baixar do Meta
        thumb_map[k]=download_thumb(str(r["thumb"]),img_dir)

    ads_agg=p.groupby(["ad","adset","campaign"]).agg(spend=("spend","sum"),impressions=("impressions","sum"),link_clicks=("link_clicks","sum"),leads=("leads","sum")).reset_index().sort_values("leads",ascending=False)
    ads=[]
    for _,r in ads_agg.iterrows():
        sp=round(float(r["spend"]),2); imp=int(r["impressions"]); lc=int(r["link_clicks"]); ld=int(r["leads"])
        k=(str(r["ad"]),str(r["adset"]),str(r["campaign"]))
        did,is_video=crit_map.get(k,(None,False))
        ads.append({"n":str(r["ad"]),"adset":str(r["adset"]),"camp":str(r["campaign"]),
            "status":ad_status.get((str(r["campaign"]),str(r["adset"]),str(r["ad"])),""),
            "thumb":thumb_map.get(k,""),"driveId":did or "","isVideo":bool(is_video),
            "spend":sp,"imp":imp,"lc":lc,"ld":ld,
            "ctr":round(lc/imp*100,2) if imp>0 else None,
            "cpl":round(sp/ld,2) if ld>0 else None})
    return {"camps":camps,"adsets":adsets,"ads":ads}

def meta_tables(df, img_dir, crit_img=None, crit_vid=None):
    hoje=pd.Timestamp(date.today())
    camp_status, adset_status, ad_status = build_status_maps(df)
    # ← MUDANÇA: um dicionário por grupo (cada código + "all"), cada um com os períodos 1/7/14/30/all
    result={}
    for g in filter_groups():
        subset=subset_for_group(df, g)
        result[g]={}
        for pname,n in [("1",1),("7",7),("14",14),("30",30),("all",0)]:
            p=subset[subset["date"]>=hoje-pd.Timedelta(days=n-1)] if n>0 else subset
            result[g][pname]=meta_tables_period(df,p,img_dir,camp_status,adset_status,ad_status,crit_img,crit_vid)
            print(f"     [{g}][{pname}]: {len(result[g][pname]['camps'])} camps | {len(result[g][pname]['ads'])} ads")
    return result

def meta_breakdowns(df):
    print("  Lendo breakdowns...")
    hoje_bd=pd.Timestamp(date.today())
    AGE_ORDER=["18-24","25-34","35-44","45-54","55-64","65+"]
    def seg(agg,dim):
        agg=agg[agg["spend"]>0].copy()
        agg["cpl"]=(agg["spend"]/agg["leads"]).where(agg["leads"]>0).round(2)
        return [{"n":str(r[dim]),"spend":round(float(r["spend"]),2),"ld":int(r["leads"]),"cpl":safe(r["cpl"])} for _,r in agg.iterrows()]
    try:
        df_ga=pd.read_csv(URL_GA)
        df_ga["date"]=pd.to_datetime(df_ga["Date"],errors="coerce")
        df_ga["spend"]=to_num(df_ga["Spend (Cost, Amount Spent)"])
        # ← breakdown usa Action FB Pixel Complete Registration (Offsite Conversion)
        leads_col_ga = "Action FB Pixel Complete Registration (Offsite Conversion)" if "Action FB Pixel Complete Registration (Offsite Conversion)" in df_ga.columns else "Action Leads"
        df_ga["leads"]=to_num(df_ga[leads_col_ga])
        df_ga["age"]=df_ga["Age (Breakdown)"].astype(str)
        df_ga["gender"]=df_ga["Gender (Breakdown)"].astype(str)
        # ← MUDANÇA: cada linha carrega os códigos batidos (lista), igual ao df principal
        if "Campaign Name" in df_ga.columns:
            df_ga["lct_codes"]=df_ga["Campaign Name"].apply(matched_codes)
        else:
            df_ga["lct_codes"]=[[] for _ in range(len(df_ga))]
        df_ga=df_ga.dropna(subset=["date"])
    except Exception as e: print(f"  Aviso GA: {e}"); df_ga=pd.DataFrame()
    try:
        df_pt=pd.read_csv(URL_PT)
        df_pt["date"]=pd.to_datetime(df_pt["Date"],errors="coerce")
        df_pt["spend"]=to_num(df_pt["Spend (Cost, Amount Spent)"])
        # ← breakdown usa Action FB Pixel Complete Registration (Offsite Conversion)
        leads_col_pt = "Action FB Pixel Complete Registration (Offsite Conversion)" if "Action FB Pixel Complete Registration (Offsite Conversion)" in df_pt.columns else "Action Leads"
        df_pt["leads"]=to_num(df_pt[leads_col_pt])
        df_pt["platform"]=df_pt["Platform Position (Breakdown)"].astype(str)
        # ← MUDANÇA: cada linha carrega os códigos batidos (lista)
        if "Campaign Name" in df_pt.columns:
            df_pt["lct_codes"]=df_pt["Campaign Name"].apply(matched_codes)
        else:
            df_pt["lct_codes"]=[[] for _ in range(len(df_pt))]
        df_pt=df_pt.dropna(subset=["date"])
    except Exception as e: print(f"  Aviso PT: {e}"); df_pt=pd.DataFrame()

    # ← MUDANÇA: result agora é {grupo: {periodo: {age,gender,platform}}}, grupo = código ou "all"
    result={}
    for pname,n in [("1",1),("7",7),("14",14),("30",30),("all",0)]:
        start=hoje_bd-pd.Timedelta(days=n-1) if n>0 else None
        for g in filter_groups():
            if len(df_ga)>0:
                pga = df_ga if g=="all" else df_ga[df_ga["lct_codes"].apply(lambda codes: g in codes)]
                pga=pga[(pga["date"]>=start)&(pga["date"]<=hoje_bd)] if n>0 else pga
            else: pga=df_ga
            if len(df_pt)>0:
                ppt = df_pt if g=="all" else df_pt[df_pt["lct_codes"].apply(lambda codes: g in codes)]
                ppt=ppt[(ppt["date"]>=start)&(ppt["date"]<=hoje_bd)] if n>0 else ppt
            else: ppt=df_pt
            age_d=[]; gen_d=[]; plat_d=[]
            if len(pga)>0:
                ag_age=pga[pga["age"].isin(AGE_ORDER)].groupby("age").agg(spend=("spend","sum"),leads=("leads","sum")).reset_index()
                ag_age["_o"]=ag_age["age"].apply(lambda x:AGE_ORDER.index(x) if x in AGE_ORDER else 99)
                age_d=seg(ag_age.sort_values("_o"),"age")
                ag_gen=pga[pga["gender"].isin(["female","male"])].groupby("gender").agg(spend=("spend","sum"),leads=("leads","sum")).reset_index().sort_values("leads",ascending=False)
                gen_d=seg(ag_gen,"gender")
            if len(ppt)>0:
                ag_pt=ppt.groupby("platform").agg(spend=("spend","sum"),leads=("leads","sum")).reset_index().sort_values("leads",ascending=False).head(8)
                plat_d=seg(ag_pt,"platform")
            if g not in result: result[g]={}
            result[g][pname]={"age":age_d,"gender":gen_d,"platform":plat_d}

    # ← MUDANÇA: raw agora carrega "codes" (lista) em vez de "lct" (bool)
    raw_ga=[]
    if len(df_ga)>0:
        for _,r in df_ga.iterrows():
            if pd.isna(r['date']): continue
            raw_ga.append({'d':r['date'].strftime('%d/%m/%y'),'age':str(r['age']),'gen':str(r['gender']),'sp':round(float(r['spend']),2),'ld':int(r['leads']),'codes':r['lct_codes'],'camp':str(r['Campaign Name']) if 'Campaign Name' in r.index else ''})
    raw_pt=[]
    if len(df_pt)>0:
        for _,r in df_pt.iterrows():
            if pd.isna(r['date']): continue
            raw_pt.append({'d':r['date'].strftime('%d/%m/%y'),'plat':str(r['platform']),'sp':round(float(r['spend']),2),'ld':int(r['leads']),'codes':r['lct_codes'],'camp':str(r['Campaign Name']) if 'Campaign Name' in r.index else ''})
    result['_raw_ga']=raw_ga; result['_raw_pt']=raw_pt
    return result

# ══ HOTMART ═══════════════════════════════════════════
def hotmart_data():
    print("  Lendo hotmart...")
    try:
        df=pd.read_csv(URL_HOTMART)
        df=df.rename(columns={
            "Sales History Order Date":"date","Sales History Price":"price",
            "Sales History Transaction Status":"status",
            "Sales History Tracking Source SCK":"sck",
            "Sales History Payment Method":"pgto_raw",
            "Sales History Buyer Name":"nome","Sales History Buyer Email":"email",
            "Captacao_Campaign":"utm_camp","Captacao_Medium":"utm_medium","Captacao_Content":"utm_content",
        })
        df["date"]=pd.to_datetime(df["date"],errors="coerce")
        df["price"]=to_num(df["price"])
        df=df[df["status"].isin(["APPROVED","COMPLETE"])].dropna(subset=["date"])
        print(f"     {len(df)} vendas aprovadas | {MOEDA_SIMBOLO}{df['price'].sum():,.2f}")

        df_meta_inv=None
        try:
            df_m=pd.read_csv(URL_META)
            df_m["spend"]=to_num(df_m.get("Spend (Cost, Amount Spent)",pd.Series([0]*len(df_m))))
            # ← Hotmart cruzamento usa Action FB Pixel Complete Registration (Offsite Conversion)
            leads_col_hm = "Action FB Pixel Complete Registration (Offsite Conversion)" if "Action FB Pixel Complete Registration (Offsite Conversion)" in df_m.columns else "Action Leads"
            df_m["leads"]=to_num(df_m.get(leads_col_hm, pd.Series([0]*len(df_m))))
            # ← MUDANÇA: filtra Hotmart pelo investimento de QUALQUER um dos LANCAMENTO_CODS (visão "todos os lançamentos juntos")
            if LANCAMENTO_CODS:
                df_m=df_m[df_m.get("Campaign Name",pd.Series([""])).apply(lambda c: bool(matched_codes(c)))]
            df_meta_inv=df_m
        except: pass

        camp_inv=df_meta_inv.groupby("Campaign Name")["spend"].sum().to_dict() if df_meta_inv is not None else {}
        camp_leads_d=df_meta_inv.groupby("Campaign Name")["leads"].sum().to_dict() if df_meta_inv is not None else {}
        adset_inv=df_meta_inv.groupby("Adset Name")["spend"].sum().to_dict() if df_meta_inv is not None else {}
        adset_leads_d=df_meta_inv.groupby("Adset Name")["leads"].sum().to_dict() if df_meta_inv is not None else {}
        ad_inv=df_meta_inv.groupby("Ad Name")["spend"].sum().to_dict() if df_meta_inv is not None else {}
        ad_leads_d=df_meta_inv.groupby("Ad Name")["leads"].sum().to_dict() if df_meta_inv is not None else {}
        total_inv=df_meta_inv["spend"].sum() if df_meta_inv is not None else 0

        dg=df.groupby(df["date"].dt.strftime("%d/%m/%y")).agg(vendas=("price","count"),receita=("price","sum")).reset_index().sort_values("date")
        daily={"days":dg["date"].tolist(),"vendas":dg["vendas"].tolist(),"receita":[round(v,2) for v in dg["receita"]]}

        df["canal"]=df["sck"].astype(str).str.split("|").str[0].replace({"nan":"Sem rastreio","":"Sem rastreio"})
        cg=df.groupby("canal").agg(v=("price","count"),r=("price","sum")).reset_index().sort_values("v",ascending=False)
        canal=[{"n":str(r["canal"]),"v":int(r["v"]),"r":round(float(r["r"]),2)} for _,r in cg.iterrows()]

        sg=df.groupby("sck").agg(v=("price","count"),r=("price","sum")).reset_index().sort_values("v",ascending=False)
        sck_data=[{"n":str(r["sck"]),"v":int(r["v"]),"r":round(float(r["r"]),2)} for _,r in sg.iterrows()]

        camp_col=df["utm_camp"].fillna("").astype(str).str.upper()
        df["temp"]=camp_col.apply(lambda x:"Quente" if "TT" in x else("Frio" if "TF" in x else "Sem rastreio"))
        tg=df.groupby("temp").agg(v=("price","count"),r=("price","sum")).reset_index()
        tg["_o"]=tg["temp"].map({"Quente":0,"Frio":1,"Sem rastreio":2})
        temperatura=[{"n":str(r["temp"]),"v":int(r["v"]),"r":round(float(r["r"]),2)} for _,r in tg.sort_values("_o").iterrows()]

        def fmt_pgto(m):
            m2 = str(m).strip().lower()
            if 'parcel' in m2: return 'Parcelado'
            if 'complet' in m2: return 'Completo'
            return str(m).strip() if m and str(m)!='nan' else 'Outro'
        df["tipo_pgto"]=df["pgto_raw"].fillna("").apply(fmt_pgto)
        pg=df.groupby("tipo_pgto").agg(v=("price","count"),r=("price","sum")).reset_index().sort_values("v",ascending=False)
        pagamentos=[{"n":str(r["tipo_pgto"]),"v":int(r["v"]),"r":round(float(r["r"]),2)} for _,r in pg.iterrows()]

        def build_cruzamento(col,inv_d,leads_d,label_sem):
            df[col+"_c"]=df[col].fillna("").astype(str).str.strip()
            g=df.groupby(col+"_c").agg(v=("price","count"),r=("price","sum")).reset_index().sort_values("v",ascending=False)
            result=[]
            for _,row in g.iterrows():
                name=str(row[col+"_c"])
                inv=inv_d.get(name,0)
                lds=leads_d.get(name,0)
                if inv==0:
                    for k,v in inv_d.items():
                        if name.lower() in k.lower() or k.lower() in name.lower(): inv+=v
                if lds==0:
                    for k,v in leads_d.items():
                        if name.lower() in k.lower() or k.lower() in name.lower(): lds+=v
                lds=int(lds); inv=round(inv,2)
                result.append({"n":label_sem if name in("nan","NaN","","None") else name,
                    "v":int(row["v"]),"r":round(float(row["r"]),2),"inv":inv,"lds":lds,
                    "cpl":round(inv/lds,2) if lds>0 else None,
                    "roas":round(float(row["r"])/inv,2) if inv>0 else None})
            return result

        utm_camp=build_cruzamento("utm_camp",camp_inv,camp_leads_d,"E-mail não encontrado na captação")
        publicos=build_cruzamento("utm_medium",adset_inv,adset_leads_d,"Sem público")
        criativos=build_cruzamento("utm_content",ad_inv,ad_leads_d,"Sem criativo")
        roas_geral=round(df["price"].sum()/total_inv,2) if total_inv>0 else None

        raw_rows=[]
        for _,row in df.iterrows():
            sck_v=str(row["sck"]) if pd.notna(row["sck"]) else ""
            canal_v=sck_v.split("|")[0] if sck_v else ""
            canal_v="Sem rastreio" if canal_v in ("","nan") else canal_v
            camp_v=str(row.get("utm_camp","")) if pd.notna(row.get("utm_camp","")) else ""
            pgto_v=fmt_pgto(row.get("pgto_raw",""))
            temp_v="Quente" if "TT" in camp_v.upper() else("Frio" if "TF" in camp_v.upper() else "Sem rastreio")
            raw_rows.append({"d":row["date"].strftime("%d/%m/%y"),"r":round(float(row["price"]),2),
                "sck":sck_v,"canal":canal_v,"camp":camp_v if camp_v not in("","nan","NaN") else "",
                "temp":temp_v,"pgto":pgto_v})

        vendas_raw=[]
        for _,row in df.sort_values("date",ascending=False).iterrows():
            vendas_raw.append({
                "d":row["date"].strftime("%d/%m/%Y %H:%M"),
                "dia":row["date"].strftime("%d/%m/%y"),
                "hora":int(row["date"].strftime("%H")),
                "nome":str(row.get("nome","")).title() if pd.notna(row.get("nome","")) else "—",
                "email":str(row.get("email","")) if pd.notna(row.get("email","")) else "—",
                "valor":round(float(row["price"]),2),
                "pgto":fmt_pgto(row.get("pgto_raw","")),
                "sck":str(row.get("sck","—")) if pd.notna(row.get("sck","")) else "—",
                "camp":str(row.get("utm_camp","—")) if pd.notna(row.get("utm_camp","")) else "—",
            })

        return {"daily":daily,"canal":canal,"sck":sck_data,"temperatura":temperatura,
                "pagamentos":pagamentos,"utm_camp":utm_camp,"publicos":publicos,"criativos":criativos,
                "total_inv":round(total_inv,2),"roas_geral":roas_geral,
                "raw":raw_rows,"vendas_raw":vendas_raw}
    except Exception as e:
        import traceback; traceback.print_exc()
        print(f"  Aviso Hotmart: {e}"); return None


# ══ PESQUISA ══════════════════════════════════════════
def load_pesquisa():
    print("  Lendo pesquisa..."); return pd.read_csv(sheet_url("Pesquisa"))

def pesquisa_process(df, total_leads):
    UTM_COLS=["utm_source","utm_medium","utm_campaign","utm_content"]
    SKIP_COLS=set(UTM_COLS+["Carimbo de data/hora","Timestamp","Email","email",
                             "Qual seu e-mail de cadastro no evento?",
                             "Qual seu primeiro nome?","Qual seu whatsapp?",
                             "Nome","nome","ID","id","Unnamed: 0"])
    PERGUNTAS=[c for c in df.columns
               if c not in SKIP_COLS and not c.lower().startswith("unnamed")
               and str(c).strip() and pd.api.types.is_string_dtype(df[c])
               and df[c].nunique()<=50]
    graficos=[]
    for p in PERGUNTAS:
        if p not in df.columns: continue
        vc=df[p].value_counts(); total=vc.sum()
        graficos.append({"pergunta":p,"opcoes":[{"label":str(k),"qtd":int(v),"pct":round(v/total*100,1)} for k,v in vc.items()]})
    filtros={}
    for col in UTM_COLS:
        if col in df.columns:
            filtros[col]=sorted([v for v in df[col].dropna().unique().tolist() if v and str(v)!="nan"])
    rows=[]
    for _,r in df.iterrows():
        row={}
        for p in PERGUNTAS: row[p]=str(r[p]) if p in df.columns and pd.notna(r.get(p)) else None
        for col in UTM_COLS: row[col]=str(r[col]) if col in df.columns and pd.notna(r.get(col)) else None
        rows.append(row)
    return {"total":len(df),"total_leads":int(total_leads),"graficos":graficos,"filtros":filtros,"rows":rows,"perguntas":PERGUNTAS}

# ══ INJEÇÃO ════════════════════════════════════════════
# ══ CRIATIVOS & PÚBLICOS (por ação) ═════════════════════
def build_cripub(df, crit_img, crit_vid):
    """Base diária no nível anúncio das campanhas do lançamento; o front agrega por
    criativo/público respeitando período, ação, região e temperatura.
      combos: [regiao, temp, publico, criativo, thumb, driveId, isVideo, status, acao]
      rows:   [day_idx, combo_idx, spend, imp, link_clicks, page_view, leads]"""
    if not USAR_ACOES: return None
    sub=df[df["lct_codes"].apply(bool)]
    if sub.empty: return None
    _,_,ad_status=build_status_maps(sub)
    thumb_url={}
    if "thumb" in sub.columns:
        for _,r in sub[sub["thumb"].notna()&(sub["thumb"].astype(str)!="nan")].iterrows():
            thumb_url.setdefault((str(r["campaign"]),str(r["adset"]),str(r["ad"])),str(r["thumb"]))
    agg=sub.groupby(["date","campaign","adset","ad"]).agg(
        spend=("spend","sum"),impressions=("impressions","sum"),link_clicks=("link_clicks","sum"),
        page_view=("page_view","sum"),leads=("leads","sum")).reset_index()
    combos=[]; combo_idx={}; days=[]; day_idx={}; rows=[]
    for _,r in agg.sort_values("date").iterrows():
        sp=round(float(r["spend"]),2); imp=int(r["impressions"]); ld=int(r["leads"])
        if sp==0 and imp==0 and ld==0: continue
        k=(str(r["campaign"]),str(r["adset"]),str(r["ad"]))
        if k not in combo_idx:
            partes=k[0].split("-")
            regiao=pais_da_campanha(k[0])
            mt=re.search(r"-(HOT|COLD)(-|$)",k[0].upper())
            # mesmo público em regiões diferentes: tira o prefixo da região e o sufixo -IMG
            pub=re.sub(rf"^{re.escape(regiao)}-","",k[1].strip(),flags=re.I)
            pub=re.sub(r"-IMG$","",pub,flags=re.I)
            did,is_video=criativo_do_anuncio(k[0],k[1],k[2],crit_img or {},crit_vid or {})
            termo=_LCT_TERMO_POR_LABEL[matched_codes(k[0])[0]]
            ma=next((m for m in (re.search(rf"{re.escape(t.upper())}-([A-Z0-9_]+)",k[0].upper()) for t in termo.split("|")) if m),None)
            combo_idx[k]=len(combos)
            combos.append([regiao,mt.group(1) if mt else "",pub,k[2].strip(),
                           "" if did else thumb_url.get(k,""),did or "",bool(is_video),ad_status.get(k,""),
                           ma.group(1) if ma else ""])
        d=r["date"].strftime("%d/%m/%y")
        if d not in day_idx: day_idx[d]=len(days); days.append(d)
        rows.append([day_idx[d],combo_idx[k],sp,imp,int(r["link_clicks"]),int(r["page_view"]),ld])
    return {"days":days,"combos":combos,"rows":rows}

def replace_js_const(html, name, value):
    replacement = f"const {name} = {json.dumps(value, ensure_ascii=False)};"
    pattern_start = re.compile(rf"const {name}\s*=\s*")
    m = pattern_start.search(html)
    if not m:
        print(f"  AVISO: nao encontrou const {name}")
        return html
    start = m.start()
    val_start = m.end()
    i = val_start
    depth = 0
    in_str = False
    str_char = None
    while i < len(html):
        ch = html[i]
        if in_str:
            if ch == '\\': i += 2; continue
            if ch == str_char: in_str = False
        else:
            if ch in ('"', "'", '`'): in_str = True; str_char = ch
            elif ch in ('{', '['): depth += 1
            elif ch in ('}', ']'): depth -= 1
            elif ch == ';' and depth == 0: break
        i += 1
    end = i + 1
    html = html[:start] + replacement + html[end:]
    return html

def inject_all(tpl, meta_k, meta_d, meta_dc, meta_raw_c, meta_t, meta_bd, pes, hotmart, meta_inv=None, cripub=None):
    html=Path(tpl).read_text(encoding="utf-8")
    html=replace_js_const(html,"META_KPIS",       meta_k)
    html=replace_js_const(html,"META_DAILY",       meta_d)
    html=replace_js_const(html,"META_DAILY_CAMPS", meta_dc)
    html=replace_js_const(html,"META_RAW_CAMP",    meta_raw_c)
    html=replace_js_const(html,"META_TABLES",      meta_t)
    html=replace_js_const(html,"META_BD",          meta_bd)
    html=replace_js_const(html,"META_INVEST",      meta_inv)
    html=replace_js_const(html,"PESQUISA",         pes if USAR_PESQUISA else False)
    html=replace_js_const(html,"HOTMART",           hotmart if USAR_VENDAS else False)
    html=replace_js_const(html,"DATA_GERACAO",     date.today().strftime("%Y-%m-%d"))
    # ← MUDANÇA: injeta a lista de códigos (antes era LANCAMENTO_COD string única)
    html=replace_js_const(html,"LANCAMENTO_CODS",  LANCAMENTO_CODS)
    # termo de busca de cada lançamento: a "ação" é o bloco que vem logo depois dele no nome da campanha
    html=replace_js_const(html,"ACAO_TERMOS",     dict(_LCT_TERMO_POR_LABEL) if USAR_ACOES else {})
    html=replace_js_const(html,"ACAO_PRINCIPAL",  ACAO_PRINCIPAL)
    html=replace_js_const(html,"CRIPUB",          cripub)

    _cpl_bom   = globals().get("CPL_BOM",   5.0)
    _cpl_medio = globals().get("CPL_MEDIO", 10.0)

    for k,v in [
        ("NOME_CLIENTE",   f"'{NOME_CLIENTE}'"),
        ("LOGO_LETRA",     f"'{LOGO_LETRA}'"),
        ("COR_ACENTO",     f"'{COR_ACENTO}'"),
        ("MOEDA_SIMBOLO",  f"'{MOEDA_SIMBOLO}'"),
        ("MOEDA_COD",      f"'{MOEDA}'"),
        ("CPL_BOM",        str(_cpl_bom)),
        ("CPL_MEDIO",      str(_cpl_medio)),
        ("CTR_BOM",        str(CTR_BOM)),
        ("CTR_MEDIO",      str(CTR_MEDIO)),
        ("CR_BOM",         str(CR_BOM)),
        ("CR_MEDIO",       str(CR_MEDIO)),
        ("TX_CONV_BOM",    str(TX_CONV_BOM)),
        ("TX_CONV_MEDIO",  str(TX_CONV_MEDIO)),
        ("CPM_BOM",        str(CPM_BOM)),
        ("CPM_MEDIO",      str(CPM_MEDIO)),
    ]:
        html=re.sub(rf"const {k}\s*=\s*[^;]+;", f"const {k}={v};", html, count=1)

    html=re.sub(r"\d{2}/\d{2}/\d{4} · via planilha", date.today().strftime("%d/%m/%Y")+" · via planilha", html)
    return html

# ══ MAIN ═══════════════════════════════════════════════
def main():
    print("="*60)
    print(f"Dashboard — {NOME_CLIENTE} / {', '.join(LANCAMENTO_CODS) if LANCAMENTO_CODS else 'Todos'}")
    print(f"Leads via: Action FB Pixel Complete Registration (Offsite Conversion)")
    print(f"Moeda: {MOEDA} ({MOEDA_SIMBOLO})")
    print("="*60)
    img_dir=None

    print("\n[CRIATIVOS]")
    if USAR_CRIATIVOS:
        crit_img, crit_vid = load_criativos()
    else:
        crit_img, crit_vid = {}, {}
        print("  (desativado)")

    print("\n[META ADS]")
    df_meta=load_meta()
    m_k=meta_kpis(df_meta)
    m_d=meta_daily(df_meta)
    m_dc=meta_daily_camps(df_meta)
    m_raw=meta_raw(df_meta)
    m_t=meta_tables(df_meta,img_dir,crit_img,crit_vid)
    m_bd=meta_breakdowns(df_meta)
    m_inv=build_meta_investimento(df_meta)
    cripub=build_cripub(df_meta,crit_img,crit_vid)
    if cripub: print(f"  ✓ Criativos & Públicos: {len(cripub['combos'])} veiculações | {len(cripub['rows'])} linhas")
    # ← MUDANÇA: total_leads usa o primeiro código (ou "all" se não houver nenhum) só para o log
    primeiro_grupo = LANCAMENTO_CODS[0] if LANCAMENTO_CODS else "all"
    total_leads=m_k[primeiro_grupo]["leads"]
    print(f"  ✓ {total_leads} leads (FB Pixel Offsite) [{primeiro_grupo}] | {MOEDA_SIMBOLO} {m_k[primeiro_grupo]['spend']:,.2f} invest.")

    print("\n[HOTMART]")
    if USAR_VENDAS:
        hotmart=hotmart_data()
    else:
        hotmart=None
        print("  (desativado)")

    print("\n[PESQUISA]")
    if USAR_PESQUISA:
        df_pes=load_pesquisa()
        pes=pesquisa_process(df_pes, total_leads)
        print(f"  ✓ {pes['total']} respostas")
    else:
        pes=None
        print("  (desativada)")

    print("\n[HTML]")
    if not Path(TEMPLATE_FILE).exists():
        print(f"  ERRO: {TEMPLATE_FILE} não encontrado"); return
    html=inject_all(TEMPLATE_FILE,m_k,m_d,m_dc,m_raw,m_t,m_bd,pes,hotmart,m_inv,cripub=cripub)
    Path(OUTPUT_FILE).write_text(html,encoding="utf-8")
    print(f"  ✓ {OUTPUT_FILE} ({len(html)//1024}KB)")

    data_json={
        "cliente":NOME_CLIENTE,"cor":COR_ACENTO,"letra":LOGO_LETRA,
        "lancamentos":LANCAMENTO_CODS,"moeda":MOEDA,"moeda_simbolo":MOEDA_SIMBOLO,
        "atualizado":date.today().strftime("%d/%m/%Y"),
        "kpis":{
            "spend":m_k[primeiro_grupo].get("spend"),
            "leads":m_k[primeiro_grupo].get("leads"),
            "cpl":m_k[primeiro_grupo].get("cpl")
        }
    }
    Path("data.json").write_text(json.dumps(data_json,ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"  ✓ data.json\n{'='*60}")

if __name__=="__main__":
    main()
