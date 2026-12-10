from __future__ import annotations

import hashlib
import json
import platform
import time
from dataclasses import dataclass, field
from datetime import datetime
from importlib import metadata
from pathlib import Path

import polars as pl

from . import calculo, controles, geo, red
from .config import DIR_LIBROS, ETAPAS, VERSION, Parametros, relativa
from .controles import Bitacora
from .registro import cronometrado, obtener_logger

log = obtener_logger(__name__)
PAQUETES = ("polars", "numpy", "scipy", "pandas", "geopandas", "shapely", "pyogrio", "openpyxl")


@dataclass
class ResultadoV2:
    parametros: Parametros
    distancias: pl.DataFrame
    diagnostico: pl.DataFrame
    etapas: dict[str, pl.DataFrame]
    estadisticos: dict[str, pl.DataFrame]
    bitacora: Bitacora
    reparacion: dict = field(default_factory=dict)
    tiempos: dict = field(default_factory=dict)
    archivos: dict = field(default_factory=dict)


def _ficha(ruta: Path) -> dict:
    st = ruta.stat()
    return {"ruta": relativa(ruta), "bytes": st.st_size,
            "modificado": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds")}


def insumos_geograficos(p: Parametros) -> list[Path]:
    base = {p.ruta_malla, p.ruta_sectores, *(c.archivo for c in geo.CATALOGO.values())}
    rutas = set()
    for r in base:
        rutas |= {f for f in r.parent.glob(r.stem + ".*") if f.is_file()} if r.suffix == ".shp" else {r}
    return sorted(rutas, key=str)


def huella(p: Parametros) -> str:
    base = {"version": VERSION, "red": p.parametros_red(),
            "insumos": [_ficha(r) for r in insumos_geograficos(p)]}
    return hashlib.sha256(json.dumps(base, sort_keys=True).encode()).hexdigest()[:16]


@cronometrado
def calcular_distancias(p: Parametros, bitacora: Bitacora) -> tuple[pl.DataFrame, pl.DataFrame, dict]:
    h = huella(p)
    ruta = p.dir_intermedios / f"distancias_v2_{p.version_sca}_{h}.parquet"
    ruta_diag = ruta.with_name(ruta.stem + "_diagnostico.parquet")
    ruta_rep = ruta.with_suffix(".json")
    if p.usar_cache and ruta.exists() and ruta_diag.exists() and ruta_rep.exists():
        try:
            dist = pl.read_parquet(ruta)
            diag = pl.read_parquet(ruta_diag)
            rep = json.loads(ruta_rep.read_text(encoding="utf-8"))
        except (OSError, ValueError, pl.exceptions.PolarsError) as exc:
            log.warning("caché ilegible (%s); se recalculan las distancias", exc)
        else:
            log.info("distancias desde caché (huella %s)", h)
            bitacora.incorporar(rep.pop("controles", []), " (caché)")
            controles.llave_unica(bitacora, dist, "distancias (caché)")
            controles.distancias_validas(bitacora, dist, [c for c in dist.columns if c != "cod_sca"],
                                         "distancias (caché)")
            return dist, diag, rep
    log.info("calculando distancias caminando (huella %s)", h)
    previos = len(bitacora.resultados)
    origenes = geo.sectores(p, bitacora)
    capas = geo.capas(p, bitacora)
    r = red.construir_red(p, bitacora=bitacora)
    dist, diag = red.distancias_caminando(r, origenes, capas, bitacora)
    rep = {**r.reparacion, "n_nodos": r.n_nodos, "n_nodos_total": r.n_nodos_total, "n_paralelos": r.n_paralelos}
    p.dir_intermedios.mkdir(parents=True, exist_ok=True)
    dist.write_parquet(ruta)
    diag.write_parquet(ruta_diag)
    guardado = {**rep, "controles": bitacora.como_lista()[previos:]}
    ruta_rep.write_text(json.dumps(guardado, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("distancias guardadas en %s", relativa(ruta))
    return dist, diag, rep


def distancias(p: Parametros | None = None) -> pl.DataFrame:
    dist, _, _ = calcular_distancias(p or Parametros(), Bitacora())
    return dist


def _versiones() -> dict[str, str]:
    out = {"python": platform.python_version()}
    for n in PAQUETES:
        try:
            out[n] = metadata.version(n)
        except metadata.PackageNotFoundError:
            out[n] = "no instalado"
    return out


def escribir_manifiesto(res: ResultadoV2, ruta: Path) -> None:
    man = {
        "indice": "ILSIS V2",
        "version": VERSION,
        "generado": datetime.now().isoformat(timespec="seconds"),
        "parametros": res.parametros.como_dict(),
        "huella_distancias": huella(res.parametros),
        "insumos_geograficos": [_ficha(r) for r in insumos_geograficos(res.parametros)],
        "libros_ilsis": [_ficha(DIR_LIBROS / e.archivo) for e in ETAPAS.values()],
        "entorno": _versiones(),
        "reparacion_malla": res.reparacion,
        "resultados": {k: {"sectores": df.height, "ilsis_min": float(df["ilsis_100"].min()),
                           "ilsis_max": float(df["ilsis_100"].max()),
                           "decil_1": int((df["decil"] == 1).sum())} for k, df in res.etapas.items()},
        "controles": {**res.bitacora.resumen(), "detalle": res.bitacora.como_lista()},
        "distancias_desde_cache": any(r.ambito.endswith("(caché)") for r in res.bitacora.resultados),
        "tiempos_s": res.tiempos,
        "archivos": res.archivos,
    }
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(man, ensure_ascii=False, indent=1), encoding="utf-8")


def ejecutar(p: Parametros | None = None, escribir: bool = True) -> ResultadoV2:
    p = p or Parametros()
    t0 = time.perf_counter()
    log.info("ILSIS V2 %s · origen=%s · sectores %s · cruces=%s", VERSION, p.origen, p.version_sca, p.cruces)
    b = Bitacora()
    tiempos = {}
    dist, diag, rep = calcular_distancias(p, b)
    tiempos["distancias"] = round(time.perf_counter() - t0, 1)
    etapas, ests = {}, {}
    for k, e in ETAPAS.items():
        t = time.perf_counter()
        etapas[k], ests[k] = calculo.calcular_etapa(e, dist, p, b)
        tiempos[k] = round(time.perf_counter() - t, 1)
    res = ResultadoV2(p, dist, diag, etapas, ests, b, rep, tiempos)
    if escribir:
        from . import salidas
        res.archivos = salidas.escribir(res)
        tiempos["total"] = round(time.perf_counter() - t0, 1)
        ruta = p.dir_salidas / "ILSIS_V2_manifiesto.json"
        escribir_manifiesto(res, ruta)
        res.archivos["manifiesto"] = ruta.name
    r = b.resumen()
    log.info("ILSIS V2 terminado en %.1f s · %d controles, %d avisos", time.perf_counter() - t0,
             r["controles"], r["avisos"])
    return res
