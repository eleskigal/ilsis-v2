"""Verificación independiente del ILSIS V2.

Lee las fórmulas de la hoja de cálculo de cada libro de la Consejería, las traduce
a Python y las evalúa (1) con los valores del V1 guardados en el libro, para
comprobar que la traducción reproduce el ILSIS del libro, y (2) con las variables
del V2 (distancias caminando), recalculando los percentiles de corte, para
comprobar los resultados publicados. No importa nada del paquete ilsis_v2.
"""
import re, sys, json
import numpy as np, openpyxl, polars as pl
from openpyxl.utils import column_index_from_string as ci, get_column_letter as gl

BASE = sys.argv[1]
LIBROS = {"inmediatez": ("ILSIS INMEDIATEZ.xlsx", "VERSION 04052026"),
          "emergencia": ("ILSIS EMERGENCIA.xlsx", "VERSION 04052026"),
          "integracion": ("ILSIS INTEGRACIÓN LOCAL.1.xlsx", "Hoja1")}
PCT = {"PER 10": .10, "PER 25": .25, "PER 50": .50, "PER 75": .75, "PER 90": .90}


def sig7(v):
    return float(f"{v:.7g}")


def pct_stata(x, p):
    return sig7(float(np.percentile(np.asarray(x, float), 100 * p, method="averaged_inverted_cdf")))


def traducir(f):
    f = f.lstrip("=").replace("_xlfn.", "").replace("$", "")
    f = re.sub(r"\b([A-Z]{1,3})(\d+):([A-Z]{1,3})(\d+)\b", r"R('\1',\2,'\3',\4)", f)
    f = re.sub(r"(?<!['A-Z])\b([A-Z]{1,3})(\d+)\b", r"C('\1',\2)", f)
    f = re.sub(r"(?<![<>=!])=(?!=)", "==", f).replace("<>", "!=")
    return f


def IF(c, a, b): return a if c else b
def AVERAGE(*v):
    v = [y for x in v for y in (x if isinstance(x, list) else [x])]; return sum(v) / len(v)
def SUM(*v):
    return sum(y for x in v for y in (x if isinstance(x, list) else [x]))


def evaluar(form, filas, cabeza, stats, valores_fila):
    """form: {col: [formula por fila]}; valores_fila(fila)->dict col->valor de entrada."""
    out = {}
    cols = sorted(form, key=ci)
    for k, r in enumerate(filas):
        v = dict(valores_fila(r))
        def C(c, rr, r=r, v=v):
            if rr == r: return v[c]
            return stats[(c, rr)]
        def R(c1, r1, c2, r2, r=r, v=v):
            assert r1 == r2 == r
            return [v[gl(i)] for i in range(ci(c1), ci(c2) + 1)]
        for c in cols:
            v[c] = eval(form[c][k], {"IF": IF, "AVERAGE": AVERAGE, "SUM": SUM, "C": C, "R": R, "MAX": max, "MIN": min})
        out[r] = v
    return out


rep = {}
for etapa, (archivo, hoja) in LIBROS.items():
    wf = openpyxl.load_workbook(f"{BASE}/datos/libros_ilsis/{archivo}", read_only=True)[hoja]
    wv = openpyxl.load_workbook(f"{BASE}/datos/libros_ilsis/{archivo}", read_only=True, data_only=True)[hoja]
    F = [list(r) for r in wf.iter_rows(values_only=True)]
    V = [list(r) for r in wv.iter_rows(values_only=True)]
    cab = F[0]
    i_ilsis = cab.index("ILSIS"); i_ef = cab.index("EFICIENCIA"); i_eq = cab.index("EQUIDAD")
    filas = [i + 1 for i in range(1, len(F)) if isinstance(F[i][0], (int, float)) and F[i][0] and i + 1 < 1112]
    etiquetas = {F[i][0]: i + 1 for i in range(len(F)) if isinstance(F[i][0], str) and F[i][0].strip() in {"MAX", "MIN", "PRO"} | set(PCT)}
    # columnas calculadas: desde la primera normalizada hasta ILSIS, solo las que tienen fórmula aritmética
    calc = [j for j in range(5, i_ilsis + 1) if isinstance(F[1][j], str) and F[1][j].startswith("=") and "LOOKUP" not in F[1][j] and "ROUNDUP" not in F[1][j]]
    crudas = [j for j in range(5, calc[0])]
    form = {gl(j + 1): [traducir(F[r - 1][j]) for r in filas] for j in calc}
    # columnas citadas por fila de estadístico
    usadas = set(re.findall(r"C\('([A-Z]+)',(\d+)\)", " ".join(f for fs in form.values() for f in fs[:1])))
    filas_stat = {int(rr) for _, rr in usadas if int(rr) > 1110}
    lab = {rr: F[rr - 1][0].strip() for rr in filas_stat}

    # (1) V1: valores guardados del libro
    stats1 = {(c, int(rr)): V[int(rr) - 1][ci(c) - 1] for c, rr in usadas if int(rr) > 1110}
    r1 = evaluar(form, filas, cab, stats1, lambda r: {gl(j + 1): float(V[r - 1][j] or 0) for j in crudas})
    il_libro = np.array([V[r - 1][i_ilsis] for r in filas], float)
    il_mio = np.array([r1[r][gl(i_ilsis + 1)] for r in filas])
    d1 = float(np.max(np.abs(il_libro - il_mio)))

    # (2) V2: variables del parquet publicado
    p = pl.read_parquet(f"{BASE}/resultados/ilsis_v2_{etapa}.parquet")
    cols = p.columns
    raw = cols[cols.index("localidad") + 1: cols.index("n_" + cols[cols.index("localidad") + 1])]
    assert len(raw) == len(crudas), (etapa, len(raw), len(crudas))
    idx = {int(c): k for k, c in enumerate(p["cod_sca"].to_list())}
    cod = {r: int(F[r - 1][0]) for r in filas}
    X = {gl(j + 1): p[raw[k]].to_numpy().astype(float) for k, j in enumerate(crudas)}
    stats2 = {}
    for c, rr in usadas:
        rr = int(rr)
        if rr <= 1110: continue
        t = lab[rr]; x = X[c]
        stats2[(c, rr)] = {"MAX": x.max(), "MIN": x.min(), "PRO": x.mean()}.get(t, None) if t in ("MAX", "MIN", "PRO") else pct_stata(x, PCT[t])
    r2 = evaluar(form, filas, cab, stats2, lambda r: {c: float(X[c][idx[cod[r]]]) for c in X})
    ord_ = [idx[cod[r]] for r in filas]
    def comp(col_libro, col_pq):
        mio = np.array([r2[r][gl(col_libro + 1)] for r in filas]); pub = p[col_pq].to_numpy()[ord_]
        return float(np.max(np.abs(mio - pub)))
    dif = {"ilsis": comp(i_ilsis, "ilsis"), "eficiencia": comp(i_ef, "eficiencia"), "equidad": comp(i_eq, "equidad")}
    # normalizadas
    dn = 0.0
    for k, j in enumerate(crudas):
        jn = calc[k] if k < len(calc) else None
    # puesto y decil propios
    mio = np.array([r2[r][gl(i_ilsis + 1)] for r in filas]); n = len(mio)
    orden_mio = np.empty(n, int); orden_mio[np.lexsort((np.arange(n), -mio))] = np.arange(1, n + 1)
    pq_orden = p["orden"].to_numpy()[ord_]; pq_decil = p["decil"].to_numpy()[ord_]
    dec_mio = (10 * orden_mio + n - 1) // n
    il100 = p["ilsis_100"].to_numpy()[ord_]
    rep[etapa] = {"filas": n, "v1_max_dif_ilsis_vs_libro": d1, "v2_max_dif": dif,
                  "puestos_distintos": int((orden_mio != pq_orden).sum()), "deciles_distintos": int((dec_mio != pq_decil).sum()),
                  "ilsis_100_dif": float(np.max(np.abs(il100 - 100 * mio))),
                  "cortes_v2": {f"{c}{rr}({lab[rr]})": round(v, 4) for (c, rr), v in sorted(stats2.items()) if lab[rr] not in ("MAX", "MIN", "PRO")}}
    # guardar fórmulas para documentación
    rep[etapa]["formulas"] = {cab[j]: F[1][j] for j in calc if cab[j] in ("SEGURIDAD", "EFICIENCIA", "SERVICIOS", "EQUIDAD", "ILSIS")}

json.dump(rep, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for e, r in rep.items():
    print(e, {k: v for k, v in r.items() if k not in ("cortes_v2", "formulas")})
