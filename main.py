"""
Dashboard de Incidencia Delictiva - SESNSP / RNID
FastAPI backend — datos legacy 2015-2025 + RNID 2026
Corre local: python -m uvicorn main:app --reload --port 8000
"""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
import zipfile, io
from pathlib import Path
from typing import Optional

app = FastAPI(title="Dashboard Incidencia Delictiva", version="2.2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

DATA_DIR   = Path(__file__).parent / "data"
STATIC_DIR = Path(__file__).parent / "static"

MESES = ["Enero","Febrero","Marzo","Abril","Mayo","Junio",
         "Julio","Agosto","Septiembre","Octubre","Noviembre","Diciembre"]
MESES_IDX = {m: i+1 for i, m in enumerate(MESES)}
MESES_INV = {i+1: m for i, m in enumerate(MESES)}

_cache: dict = {}

# ─── Lectura ───────────────────────────────────────────────────────────────────

def _read_csv_from_zip(zip_path: Path) -> pd.DataFrame:
    with zipfile.ZipFile(zip_path, "r") as z:
        csv_name = next((n for n in z.namelist() if n.lower().endswith(".csv")), None)
        if not csv_name:
            raise ValueError(f"No CSV en {zip_path.name}")
        raw = z.read(csv_name)
    for enc in ("utf-8-sig", "latin-1", "cp1252"):
        try:
            df = pd.read_csv(io.BytesIO(raw), encoding=enc, low_memory=False)
            return df
        except Exception:
            continue
    raise ValueError(f"No se pudo decodificar {zip_path.name}")

def _norm_col(c: str) -> str:
    l = c.lower().strip()
    if "año" in l or "anio" in l or l == "year":             return "anio"
    if ("entidad" in l or "estado" in l) and "cve" not in l: return "entidad"
    if "municipio" in l and "cve" not in l:                  return "municipio"
    if "bien jur" in l:                                      return "bien_juridico"
    if l in ("tipo_delito", "tipo de delito"):               return "tipo_delito"
    if "subtipo" in l:                                       return "subtipo_delito"
    if "modalidad" in l:                                     return "modalidad"
    if "sexo" in l:                                          return "sexo"
    if "rango" in l or "edad" in l:                          return "rango_edad"
    if l == "mes":                                           return "mes"
    if any(x in l for x in ("cantidad","total","valor","victima","delito")): return "cantidad"
    return c

def _optimize(df: pd.DataFrame) -> pd.DataFrame:
    """Convierte columnas a tipos eficientes para ahorrar RAM."""
    for col in ("entidad","municipio","tipo_delito","subtipo_delito","modalidad","bien_juridico","sexo","rango_edad"):
        if col in df.columns:
            df[col] = df[col].astype("category")
    if "anio" in df.columns:
        df["anio"] = pd.to_numeric(df["anio"], errors="coerce").fillna(0).astype("int16")
    if "mes" in df.columns:
        df["mes"] = pd.to_numeric(df["mes"], errors="coerce").fillna(0).astype("int8")
    if "cantidad" in df.columns:
        df["cantidad"] = pd.to_numeric(df["cantidad"], errors="coerce").fillna(0).astype("int32")
    return df

def _normalize_legacy(df: pd.DataFrame, tipo: str, nivel: str) -> pd.DataFrame:
    month_cols = [c for c in df.columns if c in MESES_IDX]
    id_cols    = [c for c in df.columns if c not in MESES_IDX]

    # Convertir columnas de meses a numérico ANTES del melt
    for mc in month_cols:
        df[mc] = pd.to_numeric(df[mc], errors="coerce").fillna(0)

    df_long = df.melt(id_vars=id_cols, value_vars=month_cols,
                      var_name="mes_nombre", value_name="cantidad")
    df_long["mes"] = df_long["mes_nombre"].map(MESES_IDX)
    df_long = df_long.rename(columns={c: _norm_col(c) for c in id_cols})
    df_long = df_long.drop(columns=["mes_nombre"], errors="ignore")
    df_long["fuente"]        = tipo
    df_long["tipo_registro"] = tipo
    df_long["nivel"]         = nivel
    return _optimize(df_long)

def _normalize_rnid(df: pd.DataFrame, tipo: str, nivel: str) -> pd.DataFrame:
    df = df.rename(columns={c: _norm_col(c) for c in df.columns})
    if "mes" in df.columns and df["mes"].dtype == object:
        df["mes"] = df["mes"].map(MESES_IDX).fillna(0)
    if "cantidad" not in df.columns:
        # Buscar columna numérica candidata
        excluir = {"anio","mes","entidad","municipio","tipo_delito","subtipo_delito","modalidad","sexo","rango_edad","bien_juridico"}
        cands = [c for c in df.columns if c not in excluir]
        for c in cands:
            test = pd.to_numeric(df[c], errors="coerce")
            if test.notna().sum() > len(df) * 0.5:  # más del 50% son números
                df = df.rename(columns={c: "cantidad"})
                break
    df["fuente"]        = tipo
    df["tipo_registro"] = tipo
    df["nivel"]         = nivel
    return _optimize(df)

def load_all_data(force: bool = False) -> dict:
    global _cache
    if _cache and not force:
        return _cache
    frames_d, frames_v = [], []
    for zp in sorted(DATA_DIR.glob("*.zip")):
        name = zp.stem.lower()
        try:
            raw     = _read_csv_from_zip(zp)
            is_rnid = "rnid" in name
            is_vic  = "víctimas" in name or "victimas" in name
            nivel   = "municipal" if "municipal" in name else "estatal"
            tipo    = "victimas" if is_vic else "delitos"
            df = _normalize_rnid(raw, tipo, nivel) if is_rnid else _normalize_legacy(raw, tipo, nivel)
            # Validar que cantidad existe y tiene datos
            if "cantidad" not in df.columns or df["cantidad"].sum() == 0:
                print(f"  ⚠ {zp.name} → cantidad=0 o no encontrada, cols: {list(df.columns[:8])}")
            else:
                print(f"  ✓ {zp.name} → {len(df):,} filas | suma cantidad: {int(df['cantidad'].sum()):,}")
            (frames_v if is_vic else frames_d).append(df)
        except Exception as e:
            print(f"  ✗ {zp.name}: {e}")

    def _cat(frames):
        if not frames: return pd.DataFrame()
        return pd.concat(frames, ignore_index=True)

    _cache["delitos"]  = _cat(frames_d)
    _cache["victimas"] = _cat(frames_v)
    print(f"  Cache listo → delitos:{len(_cache['delitos']):,} | víctimas:{len(_cache['victimas']):,}")
    print(f"  Suma total delitos: {int(_cache['delitos']['cantidad'].sum()) if 'cantidad' in _cache['delitos'].columns else 'N/A':,}")
    return _cache

@app.on_event("startup")
async def startup():
    print("Cargando datos...")
    load_all_data()

# ─── Helpers ───────────────────────────────────────────────────────────────────

def _safe(v):
    try:    return int(v)
    except Exception:
        try: return float(v)
        except Exception: return str(v) if v is not None else ""

def _f(df, estado=None, municipio=None, tipo_delito=None,
        anio_ini=2015, anio_fin=2026, anio=None):
    if df is None or df.empty: return pd.DataFrame()
    if estado      and "entidad"     in df.columns: df = df[df["entidad"]     == estado]
    if municipio   and "municipio"   in df.columns: df = df[df["municipio"]   == municipio]
    if tipo_delito and "tipo_delito" in df.columns: df = df[df["tipo_delito"] == tipo_delito]
    if anio is not None and "anio" in df.columns:
        df = df[df["anio"] == int(anio)]
    elif "anio" in df.columns:
        df = df[(df["anio"] >= int(anio_ini)) & (df["anio"] <= int(anio_fin))]
    return df

# ─── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/api/reload")
def api_reload():
    load_all_data(force=True)
    d = _cache
    return {"ok": True, "delitos": len(d["delitos"]), "victimas": len(d["victimas"])}

@app.get("/api/status")
def api_status():
    d = load_all_data()
    anios, estados = [], []
    if not d["delitos"].empty and "anio" in d["delitos"].columns:
        anios = sorted(int(x) for x in d["delitos"]["anio"].dropna().unique() if int(x) > 0)
    if not d["delitos"].empty and "entidad" in d["delitos"].columns:
        estados = sorted(str(x) for x in d["delitos"]["entidad"].dropna().unique())
    return {
        "archivos":       [z.name for z in DATA_DIR.glob("*.zip")],
        "total_delitos":  len(d["delitos"]),
        "total_victimas": len(d["victimas"]),
        "anios":          anios,
        "estados":        estados,
    }

@app.get("/api/estados")
def api_estados():
    d = load_all_data()
    est = set()
    for k in ("delitos","victimas"):
        if not d[k].empty and "entidad" in d[k].columns:
            est |= set(str(x) for x in d[k]["entidad"].dropna().unique())
    return {"estados": sorted(est)}

@app.get("/api/anios")
def api_anios():
    d = load_all_data()
    anios = set()
    for k in ("delitos","victimas"):
        if not d[k].empty and "anio" in d[k].columns:
            anios |= set(int(x) for x in d[k]["anio"].dropna().unique() if int(x) > 0)
    return {"anios": sorted(anios)}

@app.get("/api/tipos_delito")
def api_tipos(estado: Optional[str] = None):
    d = load_all_data(); df = d["delitos"]
    if estado and "entidad" in df.columns: df = df[df["entidad"] == estado]
    tipos = sorted(str(x) for x in df["tipo_delito"].dropna().unique()) if "tipo_delito" in df.columns else []
    return {"tipos_delito": tipos}

@app.get("/api/municipios")
def api_municipios(estado: Optional[str] = None):
    d = load_all_data(); df = d["delitos"]
    if "municipio" not in df.columns: return {"municipios": []}
    if estado and "entidad" in df.columns: df = df[df["entidad"] == estado]
    return {"municipios": sorted(str(x) for x in df["municipio"].dropna().unique())}

@app.get("/api/resumen")
def api_resumen(estado: Optional[str]=None, anio_ini: int=2015, anio_fin: int=2026):
    d = load_all_data()
    df = _f(d["delitos"], estado=estado, anio_ini=anio_ini, anio_fin=anio_fin)
    total = int(df["cantidad"].sum()) if not df.empty else 0
    top5  = []
    if not df.empty and "tipo_delito" in df.columns:
        t = df.groupby("tipo_delito")["cantidad"].sum().sort_values(ascending=False).head(5)
        top5 = [{"tipo": str(k), "total": int(v)} for k, v in t.items()]
    tend = []
    if not df.empty and "anio" in df.columns:
        t = df.groupby("anio")["cantidad"].sum().reset_index().sort_values("anio")
        tend = [{"anio": int(r.anio), "total": int(r.cantidad)} for _, r in t.iterrows()]
    mes_top = "N/D"
    if not df.empty and "mes" in df.columns:
        m = df.groupby("mes")["cantidad"].sum()
        if not m.empty: mes_top = MESES_INV.get(int(m.idxmax()), "N/D")
    return {"total": total, "top5": top5, "tendencia": tend, "mes_pico": mes_top}

@app.get("/api/serie_tiempo")
def api_serie(estado: Optional[str]=None, municipio: Optional[str]=None,
              tipo_delito: Optional[str]=None, anio_ini: int=2015, anio_fin: int=2026,
              tabla: str="delitos"):
    d = load_all_data()
    df = _f(d.get(tabla, d["delitos"]), estado=estado, municipio=municipio,
            tipo_delito=tipo_delito, anio_ini=anio_ini, anio_fin=anio_fin)
    if df.empty or "mes" not in df.columns or "anio" not in df.columns:
        return {"labels": [], "values": []}
    s = df.groupby(["anio","mes"])["cantidad"].sum().reset_index().sort_values(["anio","mes"])
    labels = [f"{MESES_INV.get(int(r.mes), r.mes)[:3]} {int(r.anio)}" for _, r in s.iterrows()]
    return {"labels": labels, "values": [int(v) for v in s["cantidad"]]}

@app.get("/api/por_tipo")
def api_por_tipo(estado: Optional[str]=None, anio: Optional[int]=None,
                 top_n: int=15, tabla: str="delitos"):
    d = load_all_data()
    df = _f(d.get(tabla, d["delitos"]), estado=estado, anio=anio)
    if df.empty or "tipo_delito" not in df.columns: return {"labels":[],"values":[]}
    a = df.groupby("tipo_delito")["cantidad"].sum().sort_values(ascending=False).head(top_n)
    return {"labels": [str(k) for k in a.index], "values": [int(v) for v in a.values]}

@app.get("/api/comparativo_estados")
def api_estados_cmp(anio: int=2024, tipo_delito: Optional[str]=None, top_n: int=20):
    d = load_all_data()
    df = _f(d["delitos"], tipo_delito=tipo_delito, anio=anio)
    if df.empty or "entidad" not in df.columns: return {"labels":[],"values":[]}
    a = df.groupby("entidad")["cantidad"].sum().sort_values(ascending=False).head(top_n)
    return {"labels": [str(k) for k in a.index], "values": [int(v) for v in a.values]}

@app.get("/api/mapa_calor")
def api_heatmap(estado: Optional[str]=None, tipo_delito: Optional[str]=None,
                anio_ini: int=2018, anio_fin: int=2026):
    d = load_all_data()
    df = _f(d["delitos"], estado=estado, tipo_delito=tipo_delito,
            anio_ini=anio_ini, anio_fin=anio_fin)
    if df.empty or "anio" not in df.columns or "mes" not in df.columns:
        return {"anios":[],"meses":[],"matrix":[]}
    pivot = df.groupby(["anio","mes"])["cantidad"].sum().unstack(fill_value=0)
    return {
        "anios":  [int(a) for a in pivot.index],
        "meses":  [MESES_INV.get(int(m), str(m)) for m in pivot.columns],
        "matrix": [[int(v) for v in row] for row in pivot.values]
    }

@app.get("/api/top_municipios")
def api_municipios_top(estado: Optional[str]=None, anio: Optional[int]=None, top_n: int=10):
    d = load_all_data()
    df = _f(d["delitos"], estado=estado, anio=anio)
    if df.empty or "municipio" not in df.columns: return {"labels":[],"values":[]}
    a = df.groupby("municipio")["cantidad"].sum().sort_values(ascending=False).head(top_n)
    return {"labels": [str(k) for k in a.index], "values": [int(v) for v in a.values]}

@app.get("/api/victimas_sexo")
def api_sexo(estado: Optional[str]=None, anio: Optional[int]=None):
    d = load_all_data()
    df = _f(d["victimas"], estado=estado, anio=anio)
    if df.empty or "sexo" not in df.columns: return {"labels":[],"values":[]}
    a = df.groupby("sexo")["cantidad"].sum().sort_values(ascending=False)
    return {"labels": [str(k) for k in a.index], "values": [int(v) for v in a.values]}

@app.get("/api/tendencia_anual_tipo")
def api_tendencia_tipo(estado: Optional[str]=None, tipo_delito: Optional[str]=None,
                       anio_ini: int=2015, anio_fin: int=2026):
    d = load_all_data()
    df = _f(d["delitos"], estado=estado, tipo_delito=tipo_delito,
            anio_ini=anio_ini, anio_fin=anio_fin)
    if df.empty or "anio" not in df.columns: return {"labels":[],"datasets":[]}
    PAL = ["#4f8ef7","#10b981","#f59e0b","#ef4444","#7c3aed"]
    anios = sorted(int(x) for x in df["anio"].dropna().unique() if int(x) > 0)
    if tipo_delito:
        s = df.groupby("anio")["cantidad"].sum().reset_index().sort_values("anio")
        return {"labels": [int(r.anio) for _,r in s.iterrows()],
                "datasets": [{"label": tipo_delito, "data": [int(r.cantidad) for _,r in s.iterrows()], "color": PAL[0]}]}
    if "tipo_delito" not in df.columns: return {"labels":[],"datasets":[]}
    top5 = df.groupby("tipo_delito")["cantidad"].sum().sort_values(ascending=False).head(5).index.tolist()
    datasets = []
    for i, t in enumerate(top5):
        sub = df[df["tipo_delito"] == t].groupby("anio")["cantidad"].sum()
        datasets.append({"label": str(t)[:40], "data": [int(sub.get(a, 0)) for a in anios], "color": PAL[i % len(PAL)]})
    return {"labels": anios, "datasets": datasets}

@app.get("/api/tabla")
def api_tabla(estado: Optional[str]=None, municipio: Optional[str]=None,
              tipo_delito: Optional[str]=None, anio_ini: int=2015, anio_fin: int=2026,
              tabla: str="delitos", page: int=1, per_page: int=100):
    d = load_all_data()
    df = _f(d.get(tabla, d["delitos"]), estado=estado, municipio=municipio,
            tipo_delito=tipo_delito, anio_ini=anio_ini, anio_fin=anio_fin)
    if df.empty: return {"total":0,"page":1,"pages":1,"cols":[],"rows":[]}
    group_cols = [c for c in ("entidad","municipio","tipo_delito","subtipo_delito","anio","mes") if c in df.columns]
    agg = df.groupby(group_cols)["cantidad"].sum().reset_index()
    agg = agg.sort_values(["anio","mes"] if "mes" in agg.columns else ["anio"], ascending=False)
    if "mes" in agg.columns:
        agg["mes_nombre"] = agg["mes"].map(MESES_INV)
    total  = len(agg)
    pages  = max(1, (total + per_page - 1) // per_page)
    page   = max(1, min(page, pages))
    chunk  = agg.iloc[(page-1)*per_page: page*per_page]
    rows   = [[_safe(v) for v in row] for row in chunk.fillna("").values.tolist()]
    return {"total": total, "page": page, "pages": pages, "cols": list(chunk.columns), "rows": rows}

@app.get("/api/exportar_csv")
def api_exportar_csv(estado: Optional[str]=None, municipio: Optional[str]=None,
                     tipo_delito: Optional[str]=None, anio_ini: int=2015, anio_fin: int=2026,
                     tabla: str="delitos"):
    d = load_all_data()
    df = _f(d.get(tabla, d["delitos"]), estado=estado, municipio=municipio,
            tipo_delito=tipo_delito, anio_ini=anio_ini, anio_fin=anio_fin)
    group_cols = [c for c in ("entidad","municipio","tipo_delito","subtipo_delito","anio","mes") if c in df.columns]
    agg = df.groupby(group_cols)["cantidad"].sum().reset_index()
    buf = io.StringIO(); agg.to_csv(buf, index=False, encoding="utf-8-sig"); buf.seek(0)
    return StreamingResponse(io.BytesIO(buf.getvalue().encode("utf-8-sig")), media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=incidencia_{tabla}.csv"})

@app.get("/api/exportar_excel")
def api_exportar_excel(estado: Optional[str]=None, municipio: Optional[str]=None,
                       tipo_delito: Optional[str]=None, anio_ini: int=2015, anio_fin: int=2026,
                       tabla: str="delitos"):
    d = load_all_data()
    df = _f(d.get(tabla, d["delitos"]), estado=estado, municipio=municipio,
            tipo_delito=tipo_delito, anio_ini=anio_ini, anio_fin=anio_fin)
    group_cols = [c for c in ("entidad","municipio","tipo_delito","subtipo_delito","anio","mes") if c in df.columns]
    agg = df.groupby(group_cols)["cantidad"].sum().reset_index()
    if "mes" in agg.columns:
        agg["mes_nombre"] = agg["mes"].map(MESES_INV)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        agg.to_excel(w, index=False, sheet_name="Incidencia")
    buf.seek(0)
    return StreamingResponse(buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=incidencia_{tabla}.xlsx"})

# ─── Frontend ──────────────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.get("/", response_class=HTMLResponse)
def root():
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")
