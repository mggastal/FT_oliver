"""Gera um dash estático (backup) de cada lançamento antigo, com o template atual.
Uso: python3 gerar_backup.py            -> todos os de LANCAMENTOS
     python3 gerar_backup.py CTPMAY26   -> só um
Imagens dos anúncios ficam salvas em imgs_backup/ (os links da Meta vencem em semanas).
Depois de criar um novo, acrescentar a linha dele em menu.js.
"""
import sys, io, re, datetime, hashlib, concurrent.futures as cf
from pathlib import Path
from urllib.parse import urlparse
import requests, pandas as pd
import gerador_lancamento_gratuito as g

# arquivo -> (código exibido, termo(s) no nome da campanha, ação principal)
LANCAMENTOS = {
    "21FEB26-FEV_2026":     ("CTP 21FEB26", "21FEB26", "CAPT"),
    "07MAR26-MAR_2026":     ("07MAR26",     "07MAR26", "CAPT"),
    "SWING-MAR_2026":       ("SWING 21MAR26", "21MAR26|SWING-AQUECIMENTO", "CAPT"),
    "CTPMAY26-MAI_2026":    ("CTPMAY26",    "CTPMAY26", "CAPT"),
    "SWING02-JUN_2026":     ("SWING02",     "SWING02-JUN26|SWING02", "CAPT"),
    "TRADINGKIDS-JUN_2026": ("TRADINGKIDS", "TRADINGKIDS-JUN26", ""),
    "BLACKJUL26-JUL_2026":  ("BLACKJUL26",  "BLACKJUL26", "CAPT"),
    "VIPCLUB01-AGO_2026":   ("VIPCLUB01",   "VIPCLUB01", "CAPT"),
}
PASTA_IMG = Path("imgs_backup")

_cache = {}
_read = pd.read_csv
def _read_cache(u, *a, **k):
    if not str(u).startswith("http"): return _read(u, *a, **k)
    if u not in _cache:
        r = requests.get(u, timeout=120); r.raise_for_status(); _cache[u] = r.content
    return _read(io.BytesIO(_cache[u]), *a, **k)
pd.read_csv = _read_cache

def nome_img(url):
    base = Path(urlparse(str(url)).path).stem
    return re.sub(r"[^A-Za-z0-9_-]", "", base)[:80] or hashlib.md5(str(url).encode()).hexdigest()

def baixa(url):
    """Baixa a miniatura uma vez (reduzida a 480px) e devolve o caminho local; '' se falhar."""
    from PIL import Image
    dst = PASTA_IMG / f"{nome_img(url)}.jpg"
    if dst.exists(): return str(dst)
    try:
        r = requests.get(url, timeout=30); r.raise_for_status()
        im = Image.open(io.BytesIO(r.content)).convert("RGB"); im.thumbnail((480, 860))
        im.save(dst, "JPEG", quality=78, optimize=True); return str(dst)
    except Exception as e:
        print("   imagem falhou:", nome_img(url), str(e)[:60]); return ""

def ajusta_backup(s):
    """Backup abre em "Tudo" (o dash atual abre em 30d) e não chama as outras ações de lead magnets."""
    a = '<button class="pb active" onclick="setPeriod(30,this)">30d</button>'
    b = '<button class="pb" onclick="setPeriod(0,this)" data-i18n="period_tudo">Tudo</button>'
    assert a in s and b in s, "botões de período mudaram no template"
    s = s.replace(a, a.replace(" active", "")).replace(b, b.replace('"pb"', '"pb active"'))
    s = re.sub(r"(\bperiodDays\s*=\s*)30\b", r"\g<1>0", s, count=1)
    l = "acoes_lm:         'Lead magnets'"
    return s.replace(l, l.replace("Lead magnets", "Outras ações"), 1).replace(l, l.replace("Lead magnets", "Otras acciones"), 1)

def gera(arq):
    label, termo, principal = LANCAMENTOS[arq]
    g._LCT_PAIRS = [(label, termo)]; g.LANCAMENTO_CODS = [label]; g._LCT_TERMO_POR_LABEL = {label: termo}
    g.ACAO_PRINCIPAL = principal
    df = g.load_meta(); df = df[df["lct_codes"].apply(bool)].copy()
    fim = df.loc[df["spend"] > 0, "date"].max().date()
    # "hoje" = último dia do lançamento: 7d/14d/30d e a data do rodapé ficam relativos a ele
    g.date = type("DataFixa", (datetime.date,), {"today": classmethod(lambda c: fim)})
    urls = [u for u in df["thumb"].dropna().unique() if str(u).startswith("http")]
    por_nome = {nome_img(u): u for u in urls}
    PASTA_IMG.mkdir(exist_ok=True)
    with cf.ThreadPoolExecutor(12) as ex: loc = dict(zip(por_nome, ex.map(baixa, por_nome.values())))
    df["thumb"] = df["thumb"].map(lambda u: loc.get(nome_img(u), "") if isinstance(u, str) else "")
    bd = g.meta_breakdowns(df)
    bd["all"] = bd[label]
    for k in ("_raw_ga", "_raw_pt"): bd[k] = [r for r in bd[k] if r["codes"]]
    html = g.inject_all(g.TEMPLATE_FILE, g.meta_kpis(df), g.meta_daily(df), g.meta_daily_camps(df), g.meta_raw(df),
                        g.meta_tables(df, None, {}, {}), bd, None, None, None, cripub=g.build_cripub(df, {}, {}))
    html = ajusta_backup(html)
    Path(f"{arq}.html").write_text(html, encoding="utf-8")
    print(f"RESUMO {arq} | {df.date.min().date()} a {fim} | {df.spend.sum():.2f} | {int(df.leads.sum())} leads | "
          f"ga {sum(r['sp'] for r in bd['_raw_ga']):.2f} pt {sum(r['sp'] for r in bd['_raw_pt']):.2f} | imgs {sum(bool(v) for v in loc.values())}/{len(loc)} | {len(html)//1024}KB")

if __name__ == "__main__":
    for a in (sys.argv[1:] or LANCAMENTOS):
        gera(next(k for k in LANCAMENTOS if a in (k, LANCAMENTOS[k][0])))
