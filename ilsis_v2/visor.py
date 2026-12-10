from __future__ import annotations

import base64
import json
import shutil
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import polars as pl
import scipy.sparse as sp
import shapely
from pandas import isna as pd_isna
from scipy.spatial import cKDTree

from . import geo, insumos, red
from .config import ETAPAS, PONDERACIONES, VERSION
from .mapas import DECILES
from .registro import cronometrado, obtener_logger

log = obtener_logger(__name__)
PLANTILLA = Path(__file__).with_name("visor.html")
ESCALA_M = 10
SIMPLIFICAR_M = 12
RADIO_VECINOS_M = 2000
N_VECINOS = 12
SIMPLIFICAR_VIAS_M = 3
ETIQUETAS_BASE = {"vias": "Vía principal", "corazones": "Corazón productivo"}


def _trazo(geom, x0: float, y1: float) -> str:
    partes = []
    for poli in getattr(geom, "geoms", [geom]):
        for anillo in [poli.exterior, *poli.interiors]:
            xy = np.asarray(anillo.coords)[:, :2]
            px = np.round((xy[:, 0] - x0) / ESCALA_M).astype(int)
            py = np.round((y1 - xy[:, 1]) / ESCALA_M).astype(int)
            puntos = [(a, b) for i, (a, b) in enumerate(zip(px, py)) if i == 0 or (a, b) != (px[i - 1], py[i - 1])]
            if len(puntos) >= 3:
                partes.append("M" + "L".join(f"{a} {b}" for a, b in puntos) + "Z")
    return "".join(partes)


N_AVENIDAS = 45
PASO_ETIQUETA_M = 3000
TILDES = {"BOYACA": "Boyacá", "ELIECER": "Eliécer", "GAITAN": "Gaitán", "AMERICAS": "Américas", "MEDELLIN": "Medellín",
          "GOMEZ": "Gómez", "JOSE": "José", "CONSTITUCION": "Constitución", "BATALLON": "Batallón", "GALAN": "Galán",
          "COLON": "Colón", "BOLIVAR": "Bolívar", "MEJIA": "Mejía", "RODRIGUEZ": "Rodríguez", "GONZALEZ": "González",
          "MARIA": "María", "JIMENEZ": "Jiménez", "QUESADA": "Quesada", "CORDOBA": "Córdoba", "TUNJUELITO": "Tunjuelito",
          "BOGOTA": "Bogotá", "EUCARISTICO": "Eucarístico", "PEREZ": "Pérez", "LOPEZ": "López", "SANCHEZ": "Sánchez", "VI": "VI", "GERMAN": "Germán", "CORTES": "Cortés"}


def _nombre_via(n: str) -> str:
    palabras = [TILDES.get(w, w.capitalize() if w not in ("DE", "DEL", "LA", "LAS", "LOS", "AL", "Y") else w.lower())
                for w in n.split()]
    return " ".join(palabras).replace("Avenida ", "Av. ", 1).replace("Autopista ", "Autop. ", 1)


def etiquetas(p, loc: gpd.GeoDataFrame, crs, x0: float, y1: float) -> dict:
    """Puntos de etiqueta para localidades y avenidas principales, en unidades del mapa (ESCALA_M metros)."""
    a_mapa = lambda x, y: (round((x - x0) / ESCALA_M, 1), round((y1 - y) / ESCALA_M, 1))
    locs = []
    for n, g in zip(loc["localidad"], loc.to_crs(crs).geometry):
        x, y = a_mapa(*g.representative_point().coords[0])
        locs.append({"n": n, "x": x, "y": y})
    m = gpd.read_file(p.ruta_malla, columns=["MVINOMBRE"]).to_crs(crs)
    m["n"] = m["MVINOMBRE"].fillna("").str.strip()
    m = m[m["n"].str.match(r"^(AVENIDA|AUTOPISTA)\s")]
    m["l"] = m.length
    vias = []
    for n, l in m.groupby("n")["l"].sum().sort_values(ascending=False).head(N_AVENIDAS).items():
        linea = shapely.line_merge(shapely.union_all(m.loc[m["n"] == n].geometry.to_numpy()))
        partes = sorted(getattr(linea, "geoms", [linea]), key=lambda g: -g.length)
        for parte in partes[:2]:
            for d in np.arange(PASO_ETIQUETA_M / 2, max(parte.length, 1), PASO_ETIQUETA_M) if parte.length > 600 else []:
                a, b = parte.interpolate(max(d - 60, 0)), parte.interpolate(min(d + 60, parte.length))
                ang = float(np.degrees(np.arctan2(-(b.y - a.y), b.x - a.x)))
                ang = ang - 180 if ang > 90 else ang + 180 if ang < -90 else ang
                x, y = a_mapa(*parte.interpolate(d).coords[0])
                vias.append({"n": _nombre_via(n), "x": x, "y": y, "a": round(ang, 1), "p": round(float(l))})
    return {"localidades": locs, "vias": vias}


def datos_visor(res, capa: gpd.GeoDataFrame, loc: gpd.GeoDataFrame) -> dict:
    p = res.parametros
    u = capa[capa["universo"]].sort_values("cod_sca").reset_index(drop=True)
    u["geometry"] = u.geometry.simplify(SIMPLIFICAR_M, preserve_topology=True)
    x0, _, _, y1 = u.total_bounds
    origenes = geo.sectores(p).set_index("cod_sca").loc[u["cod_sca"]].reset_index()
    capas = geo.capas(p)
    dist = res.distancias.to_pandas().set_index("cod_sca").loc[u["cod_sca"]]
    ox = (origenes.geometry.x.to_numpy() - x0) / ESCALA_M
    oy = (y1 - origenes.geometry.y.to_numpy()) / ESCALA_M
    arbol = cKDTree(np.c_[origenes.geometry.x, origenes.geometry.y])
    d, j = arbol.query(np.c_[origenes.geometry.x, origenes.geometry.y], k=N_VECINOS + 1,
                       distance_upper_bound=RADIO_VECINOS_M)
    vecinos = [[int(b) for a, b in zip(fd[1:], fj[1:]) if np.isfinite(a)] for fd, fj in zip(d, j)]

    etapas = {}
    for k, e in ETAPAS.items():
        df = res.etapas[k].to_pandas().set_index("cod_sca").loc[u["cod_sca"]]
        servicios = [{"clave": v.clave, "etiqueta": v.etiqueta, "prioridad": "alta" if v.peso == 1 else "media"}
                     for v in e.variables if v.grupo == "servicios"]
        base = [{"clave": c, "etiqueta": ETIQUETAS_BASE[c], "prioridad": "eficiencia"} for c in ETIQUETAS_BASE]
        etapas[k] = {
            "nombre": e.nombre, "trayectos": base + servicios,
            "ilsis": np.round(df["ilsis_100"].to_numpy(), 1).tolist(),
            "decil": df["decil"].astype(int).tolist(), "orden": df["orden"].astype(int).tolist(),
        }
        est = {r["clave"]: {s: r[s] for s in ("MIN", "MAX", "P50", "P75", "P90")}
               for r in res.estadisticos[k].iter_rows(named=True)}
        propias = [v for v in e.variables if v.clave not in capas]
        etapas[k]["modelo"] = {
            "variables": [{"clave": v.clave, "etiqueta": v.etiqueta, "norma": v.norma, "distancia": v.clave in capas}
                          for v in e.variables],
            "est": est,
            "ponderacion": [{"nombre": c.nombre, "terminos": [list(t) for t in c.terminos], "divisor": c.divisor}
                            for c in PONDERACIONES[k].componentes],
            "insumos": {v.clave: df[v.clave].astype(float).round(6).tolist() for v in propias},
            "componentes": {c: np.round(df[c].to_numpy() * 100, 3).tolist()
                            for c in ("seguridad", "servicios", "eficiencia", "equidad")},
            "ilsis": np.round(df["ilsis_100"].to_numpy(), 4).tolist(),
        }
        if k == "inmediatez":
            etapas[k]["arriendo"] = {t: df[f"disponible_{t}"].fillna(False).astype(bool).astype(int).tolist()
                                     for t in "abcd"}
            etapas[k]["arriendo_2026"] = [None if pd_isna(v) else int(round(v, -3)) for v in df["arriendo_2026"]]
            etapas[k]["tipologias"] = {t: int(v) for t, v in insumos.tipologias(e).items()}
        if k == "integracion":
            etapas[k]["pimi"] = df["pimi"].astype(bool).astype(int).tolist()

    ancho = int(np.ceil((u.total_bounds[2] - x0) / ESCALA_M))
    alto = int(np.ceil((y1 - u.total_bounds[1]) / ESCALA_M))
    return {
        "_marco": (x0, y1, capas),
        "version": VERSION, "generado": date.today().isoformat(), "escala_m": ESCALA_M, "caja": [ancho, alto], "deciles": DECILES,
        "sectores": [{"c": int(c), "n": n, "l": l, "d": _trazo(g, x0, y1), "x": round(float(a), 1), "y": round(float(b), 1),
                      "mx": round(float(a) * ESCALA_M, 2), "my": round(float(b) * ESCALA_M, 2)}
                     for c, n, l, g, a, b in zip(u["cod_sca"], u["nombre_sca"], u["localidad"], u.geometry, ox, oy)],
        "localidades": [{"n": n, "d": _trazo(g.simplify(SIMPLIFICAR_M), x0, y1)} for n, g in zip(loc["localidad"], loc.geometry)],
        "etiquetas": etiquetas(p, loc, u.crs, x0, y1),
        "vecinos": vecinos,
        "caminando": {c: np.round(dist[c].to_numpy()).astype(int).tolist() for c in capas},
        "etapas": etapas,
    }


def _b64(a: np.ndarray) -> str:
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode("ascii")


def _red(p, capas: dict[str, gpd.GeoDataFrame]) -> dict[str, np.ndarray]:
    from .flujo import huella
    ruta = p.dir_intermedios / f"visor_red_{huella(p)}.npz"
    if p.usar_cache and ruta.exists():
        with np.load(ruta) as z:
            return {k: z[k] for k in z.files}
    r = red.construir_red(p)
    g = sp.triu(r.grafo, k=1).tocoo()
    out = {"xy": r.xy.astype(np.float64), "u": g.row.astype(np.int32), "v": g.col.astype(np.int32),
           "w": g.data.astype(np.float32)}
    for clave, capa in capas.items():
        c = capa.to_crs(r.crs)
        c = c[c.geometry.notna() & ~c.geometry.is_empty][["geometry"]].reset_index(drop=True)
        out[f"n_{clave}"], out[f"d_{clave}"] = red._destinos(r, c)
    p.dir_intermedios.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(ruta, **out)
    return out


def datos_red(res, capas: dict[str, gpd.GeoDataFrame], x0: float, y1: float) -> dict:
    """Malla vial reparada y destinos para trazar rutas y simular puntos en el navegador (metros, y hacia abajo)."""
    p = res.parametros
    z = _red(p, capas)
    xy = np.c_[z["xy"][:, 0] - x0, y1 - z["xy"][:, 1]].astype(np.float32)
    destinos = {c: {"n": _b64(z[f"n_{c}"].astype(np.int32)), "d": _b64(z[f"d_{c}"].astype(np.float32))}
                for c in capas}
    puntos = {c: np.round(np.c_[g.geometry.x - x0, y1 - g.geometry.y]).astype(int).ravel().tolist()
              for c, g in capas.items() if set(g.geom_type) <= {"Point"}}
    vias = []
    for geom in capas["vias"].geometry.simplify(SIMPLIFICAR_VIAS_M):
        for linea in getattr(geom, "geoms", [geom]):
            c = np.asarray(linea.coords)[:, :2]
            vias.append(np.round(np.c_[c[:, 0] - x0, y1 - c[:, 1]]).astype(int).ravel().tolist())
    return {"k_salidas": p.k_salidas, "margen_salida_m": p.margen_salida_m, "n_nodos": len(xy),
            "xy": _b64(xy), "u": _b64(z["u"]), "v": _b64(z["v"]), "w": _b64(z["w"]),
            "destinos": destinos, "puntos": puntos, "vias": vias}


@cronometrado
def escribir(res, capa: gpd.GeoDataFrame, loc: gpd.GeoDataFrame, destino: Path) -> dict[str, str]:
    destino.mkdir(parents=True, exist_ok=True)
    datos = datos_visor(res, capa, loc)
    x0, y1, capas = datos.pop("_marco")
    malla = datos_red(res, capas, x0, y1)
    texto_red = json.dumps(malla, ensure_ascii=False, separators=(",", ":"))
    (destino / "red.js").write_text("window.ILSIS_RED=" + texto_red + ";\n", encoding="utf-8")
    log.info("visor: malla de %d nodos y %d tramos, %.0f kB", malla["n_nodos"], len(base64.b64decode(malla["w"])) // 4,
             len(texto_red.encode()) / 1024)
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    (destino / "datos.js").write_text("window.ILSIS=" + texto + ";\n", encoding="utf-8")
    shutil.copyfile(PLANTILLA.with_name("metodo.html"), destino / "index.html")
    shutil.copyfile(PLANTILLA, destino / "mapa.html")
    (destino / "metodo.html").unlink(missing_ok=True)
    log.info("visor: %d sectores, datos de %.0f kB", len(datos["sectores"]), len(texto.encode()) / 1024)
    return {"visor": "visor/index.html (entrada) y visor/mapa.html"}
