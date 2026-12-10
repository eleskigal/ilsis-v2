from __future__ import annotations

import warnings
from collections import defaultdict
from dataclasses import dataclass, field

import geopandas as gpd
import numpy as np
import pandas as pd
import polars as pl
import scipy.sparse as sp
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree
from shapely.geometry import LineString
from shapely.ops import substring

from . import controles
from .config import Parametros
from .controles import Bitacora
from .errores import ErrorInsumo, ErrorRed
from .registro import cronometrado, obtener_logger

log = obtener_logger(__name__)
TIPOS_LOCALES = ("CL", "KR", "TV", "DG")
EPS_CORTE = 0.01
EPS_DESTINO = 1e-6  # csgraph ignora las aristas de peso cero


@dataclass
class Red:
    grafo: sp.csr_matrix
    xy: np.ndarray
    arbol: cKDTree
    n_nodos_total: int
    n_tramos: int
    n_paralelos: int
    reparacion: dict = field(default_factory=dict)
    k_salidas: int = 8
    margen_salida_m: float = 50.0
    tolerancia_destino_m: float = 20.0
    crs: str = "EPSG:3116"

    @property
    def n_nodos(self) -> int:
        return len(self.xy)

    def salidas(self, xy: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        k = max(2, min(self.k_salidas, self.n_nodos))
        d, j = self.arbol.query(xy, k=k)
        return np.where(d <= d[:, :1] + self.margen_salida_m, d, np.inf), j


def _extremos(geoms: np.ndarray, decimales: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ini = np.round(np.array([g.coords[0][:2] for g in geoms]), decimales)
    fin = np.round(np.array([g.coords[-1][:2] for g in geoms]), decimales)
    nodos, idx = np.unique(np.vstack([ini, fin]), axis=0, return_inverse=True)
    idx = idx.ravel()
    return nodos, idx[: len(geoms)], idx[len(geoms):]


def _cruces_en_t(m: gpd.GeoDataFrame, geoms: np.ndarray, largo: np.ndarray, decimales: int, tol: float,
                 crs: str, cortes: dict, conectores: list) -> int:
    nodos, u, v = _extremos(geoms, decimales)
    grado = np.bincount(np.r_[u, v], minlength=len(nodos))
    pend = np.flatnonzero(grado == 1)
    pts = gpd.GeoSeries(gpd.points_from_xy(nodos[pend, 0], nodos[pend, 1]), crs=crs)
    ip, il = m.sindex.query(pts, predicate="dwithin", distance=tol)
    ajena = (u[il] != pend[ip]) & (v[il] != pend[ip])
    ip, il = ip[ajena], il[ajena]
    if not len(ip):
        return 0
    d = pts.iloc[ip].distance(m.geometry.iloc[il], align=False).to_numpy()
    orden = np.lexsort((d, ip))
    ip, il, d = ip[orden], il[orden], d[orden]
    primero = np.r_[True, ip[1:] != ip[:-1]]
    n = 0
    for p, linea, dist in zip(ip[primero], il[primero], d[primero]):
        s = geoms[linea].project(pts.iloc[p])
        q = geoms[linea].interpolate(s)
        if EPS_CORTE < s < largo[linea] - EPS_CORTE:
            cortes[linea].append(s)
        if dist > EPS_CORTE:
            conectores.append(LineString([pts.iloc[p], q]))
        n += 1
    return n


def _cruces_sin_nodo(m: gpd.GeoDataFrame, geoms: np.ndarray, modo: str, cortes: dict) -> int:
    if modo == "ninguno":
        return 0
    a, b = m.sindex.query(m.geometry, predicate="crosses")
    sel = a < b
    a, b = a[sel], b[sel]
    if modo == "locales":
        if "MVITIPO" in m:
            local = m["MVITIPO"].isin(TIPOS_LOCALES).to_numpy()
        else:
            log.warning("la malla no trae MVITIPO: se unen todos los cruces sin nodo")
            local = np.ones(len(m), bool)
        sel = local[a] & local[b]
        a, b = a[sel], b[sel]
    n = 0
    for x, y in zip(a, b):
        inter = geoms[x].intersection(geoms[y])
        for p in getattr(inter, "geoms", [inter]):
            if p.geom_type != "Point":
                continue
            cortes[x].append(geoms[x].project(p))
            cortes[y].append(geoms[y].project(p))
            n += 1
    return n


def _reparar(m: gpd.GeoDataFrame, p: Parametros) -> tuple[gpd.GeoSeries, dict]:
    geoms = m.geometry.to_numpy()
    largo = m.length.to_numpy()
    cortes: dict[int, list[float]] = defaultdict(list)
    conectores: list[LineString] = []
    est = {"t_unidas": _cruces_en_t(m, geoms, largo, p.decimales_nodo, p.tolerancia_t_m, p.crs, cortes, conectores),
           "cruces_unidos": _cruces_sin_nodo(m, geoms, p.cruces, cortes)}
    nuevas = []
    for i, g in enumerate(geoms):
        if i not in cortes:
            nuevas.append(g)
            continue
        s = np.unique(np.r_[0.0, [c for c in cortes[i] if EPS_CORTE < c < largo[i] - EPS_CORTE], largo[i]])
        nuevas.extend(substring(g, s0, s1) for s0, s1 in zip(s[:-1], s[1:]))
    nuevas.extend(conectores)
    est["tramos_partidos"] = len(cortes)
    est["conectores"] = len(conectores)
    return gpd.GeoSeries(nuevas, crs=p.crs), est


def _fusionar_nodos(nodos: np.ndarray, idx: np.ndarray, tol: float) -> tuple[np.ndarray, np.ndarray, int]:
    pares = np.array(sorted(cKDTree(nodos).query_pairs(r=tol)), dtype=int).reshape(-1, 2)
    if not len(pares):
        return nodos, idx, 0
    M = sp.coo_matrix((np.ones(len(pares)), (pares[:, 0], pares[:, 1])), shape=(len(nodos),) * 2)
    _, grupo = connected_components(M, directed=False)
    return pd.DataFrame(nodos).groupby(grupo).mean().to_numpy(), grupo[idx], len(pares)


def leer_malla(p: Parametros) -> gpd.GeoDataFrame:
    if not p.ruta_malla.exists():
        raise ErrorInsumo(f"no existe la malla vial {p.ruta_malla}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        m = gpd.read_file(p.ruta_malla, columns=["MVITIPO"])
    if m.crs is None:
        raise ErrorInsumo("la malla vial no declara sistema de referencia")
    return m


@cronometrado
def construir_red(p: Parametros, fuente: gpd.GeoDataFrame | None = None,
                  bitacora: Bitacora | None = None) -> Red:
    m = (fuente if fuente is not None else leer_malla(p)).to_crs(p.crs)
    m = m.explode(index_parts=False).reset_index(drop=True)
    m = m[m.geometry.notna() & ~m.geometry.is_empty].reset_index(drop=True)
    no_lineas = int((~m.geom_type.isin(["LineString"])).sum())
    if no_lineas:
        raise ErrorRed(f"la malla trae {no_lineas} geometrías que no son líneas")
    est: dict = {"tramos_originales": len(m)}
    lineas = m.geometry
    if p.reparar_malla:
        lineas, e = _reparar(m, p)
        est.update(e)
    lineas = lineas[lineas.notna() & ~lineas.is_empty & (lineas.length > 0)]
    nodos, u, v = _extremos(lineas.to_numpy(), p.decimales_nodo)
    idx = np.r_[u, v]
    if p.reparar_malla and p.tolerancia_nodo_m > 0:
        nodos, idx, est["nodos_fusionados"] = _fusionar_nodos(nodos, idx, p.tolerancia_nodo_m)
    n = len(lineas)
    tramos = (pl.DataFrame({"u": idx[:n], "v": idx[n:], "l": lineas.length.to_numpy()})
              .filter(pl.col("u") != pl.col("v"))
              .with_columns(a=pl.min_horizontal("u", "v"), b=pl.max_horizontal("u", "v")))
    por_par = tramos.group_by("a", "b").agg(l=pl.col("l").min(), k=pl.len())
    N = len(nodos)
    a, b, w = (por_par[c].to_numpy() for c in ("a", "b", "l"))
    g = sp.coo_matrix((np.r_[w, w], (np.r_[a, b], np.r_[b, a])), shape=(N, N)).tocsr()
    n_comp, lab = connected_components(g, directed=False)
    principal = np.flatnonzero(lab == np.argmax(np.bincount(lab)))
    if len(principal) < 2:
        raise ErrorRed("el componente principal de la red tiene menos de dos nodos")
    g = g[principal][:, principal].tocsr()
    xy = nodos[principal]
    red = Red(g, xy, cKDTree(xy), N, est["tramos_originales"], int((por_par["k"] > 1).sum()), est,
              p.k_salidas, p.margen_salida_m, p.tolerancia_destino_m, p.crs)
    share = red.n_nodos / N
    log.info("red: %d tramos, %d nodos (%d en el componente principal, %.1f%%), %d pares paralelos; reparación %s",
             red.n_tramos, N, red.n_nodos, 100 * share, red.n_paralelos,
             {k: v for k, v in est.items() if k != "tramos_originales"})
    if bitacora is not None:
        bitacora.registrar("componente principal dominante", "red", share >= 0.9,
                           f"{100 * share:.1f}% de los nodos en el componente principal "
                           f"({n_comp} componentes)", severidad="aviso")
    return red


def _minimo_por_nodo(j: np.ndarray, d: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    orden = np.lexsort((d, j))
    j, d = j[orden], d[orden]
    primero = np.r_[True, j[1:] != j[:-1]]
    return j[primero], d[primero]


def _destinos(red: Red, capa: gpd.GeoDataFrame) -> tuple[np.ndarray, np.ndarray]:
    if set(capa.geom_type) <= {"Point"}:
        d, j = red.salidas(np.c_[capa.geometry.x, capa.geometry.y])
        ok = np.isfinite(d)
        return _minimo_por_nodo(j[ok], d[ok])
    nodos = gpd.GeoDataFrame(geometry=gpd.points_from_xy(red.xy[:, 0], red.xy[:, 1]), crs=red.crs)
    cerca = gpd.sjoin_nearest(nodos, capa, max_distance=red.tolerancia_destino_m, distance_col="d")
    cerca = cerca[~cerca.index.duplicated()]
    j1, d1 = cerca.index.to_numpy(), cerca["d"].to_numpy()
    rep = capa.geometry.representative_point()
    _, j2 = red.arbol.query(np.c_[rep.x, rep.y])
    p2 = gpd.GeoSeries(gpd.points_from_xy(red.xy[j2, 0], red.xy[j2, 1]), crs=red.crs)
    d2 = p2.distance(capa.geometry.reset_index(drop=True), align=False).to_numpy()
    return _minimo_por_nodo(np.r_[j1, j2], np.r_[d1, d2])


def distancia_a_capa(red: Red, origenes: gpd.GeoDataFrame, capa: gpd.GeoDataFrame) -> pd.DataFrame:
    capa = capa.to_crs(red.crs)
    capa = capa[capa.geometry.notna() & ~capa.geometry.is_empty][["geometry"]].reset_index(drop=True)
    if capa.empty:
        raise ErrorInsumo("capa de destino vacía")
    nodo_dest, tramo_dest = _destinos(red, capa)
    N = red.n_nodos
    extra = sp.coo_matrix((tramo_dest + EPS_DESTINO, (np.full(len(nodo_dest), N), nodo_dest)), shape=(N + 1, N + 1))
    g = sp.bmat([[red.grafo, None], [None, sp.csr_matrix((1, 1))]]).tocsr() + extra.tocsr()
    dist = dijkstra(g, directed=True, indices=N)[:N]

    o = origenes.to_crs(red.crs)
    oxy = np.c_[o.geometry.x, o.geometry.y]
    tramos, nodos = red.salidas(oxy)
    total = tramos + dist[nodos]
    mejor = np.argmin(total, axis=1)
    fila = np.arange(len(oxy))
    d_red, tramo_o = total[fila, mejor], tramos[fila, mejor]
    rec = gpd.sjoin_nearest(o[["geometry"]], capa, distance_col="d")
    d_recta = rec[~rec.index.duplicated()]["d"].reindex(o.index).to_numpy()
    dentro = d_recta == 0
    ajustado = ~dentro & (d_red < d_recta - 1e-6)
    d_red = np.where(dentro, 0.0, np.maximum(d_red, d_recta))
    return pd.DataFrame({"d_red": d_red, "d_recta": d_recta, "tramo_origen": tramo_o, "dentro": dentro,
                         "ajustado": ajustado}, index=o.index)


@cronometrado
def distancias_caminando(red: Red, origenes: gpd.GeoDataFrame, capas: dict[str, gpd.GeoDataFrame],
                         bitacora: Bitacora | None = None) -> tuple[pl.DataFrame, pl.DataFrame]:
    out = pl.DataFrame({"cod_sca": origenes["cod_sca"].to_numpy()})
    diag = []
    for clave, capa in capas.items():
        r = distancia_a_capa(red, origenes, capa)
        out = out.with_columns(pl.Series(clave, r["d_red"].to_numpy()))
        fuera = ~r["dentro"].to_numpy()
        razon = float(np.median(r["d_red"].to_numpy()[fuera] / r["d_recta"].to_numpy()[fuera])) if fuera.any() else 1.0
        dif = r["d_red"].to_numpy() - r["d_recta"].to_numpy()
        diag.append({"variable": clave, "n_destinos": len(capa), "razon_mediana": razon,
                     "ajustados_a_recta": int(r["ajustado"].sum()),
                     "dif_mediana_m": float(np.median(dif)), "dif_p90_m": float(np.percentile(dif, 90)),
                     "tramo_origen_p90_m": float(np.percentile(r["tramo_origen"], 90))})
        log.debug("distancia %-14s razón mediana %.3f", clave, razon)
        if bitacora is not None:
            controles.caminando_no_menor_que_recta(bitacora, r["d_red"].to_numpy(), r["d_recta"].to_numpy(),
                                                   f"distancias.{clave}")
            controles.ajuste_a_la_recta(bitacora, r["ajustado"].to_numpy(), f"distancias.{clave}")
    out = out.unique("cod_sca", keep="first", maintain_order=True)
    if bitacora is not None:
        controles.distancias_validas(bitacora, out, list(capas), "distancias")
    return out, pl.DataFrame(diag)
