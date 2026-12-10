from __future__ import annotations

import dataclasses
import json
import warnings

import geopandas as gpd
import polars as pl

from . import calculo, geo, insumos
from .config import ETAPAS, N_SCA, Parametros
from .registro import cronometrado, obtener_logger

log = obtener_logger(__name__)
GPKG = "ilsis_v2_mapas.gpkg"
INK, TEXT2, LABEL, RULE, PAPER = "#2C2A25", "#4A4A42", "#6B6659", "#D8D0C7", "#FFFFFF"
ROJO, GRIS, AMARILLO, TINTE, GRIS_TINTE, GRIS_LAVADO = "#E4032E", "#616160", "#FAB62D", "#FDEEF1", "#D4D4D4", "#F1F1F1"
COLUMNAS_V1 = {"inmediatez": "BP", "emergencia": "BZ", "integracion": "CB"}
VERSIONES = {"v1": "ILSIS V1", "intermedio": "Paso intermedio", "v2": "ILSIS V2"}


def _lab(h: str) -> tuple[float, float, float]:
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    x = (0.4124 * lin[0] + 0.3576 * lin[1] + 0.1805 * lin[2]) / 0.95047
    y = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    z = (0.0193 * lin[0] + 0.1192 * lin[1] + 0.9505 * lin[2]) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116  # noqa: E731
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def _hex(L: float, a: float, b: float) -> str:
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200
    g = lambda t: t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787  # noqa: E731
    x, y, z = 0.95047 * g(fx), g(fy), 1.08883 * g(fz)
    lin = (3.2406 * x - 1.5372 * y - 0.4986 * z, -0.9689 * x + 1.8758 * y + 0.0415 * z,
           0.0557 * x - 0.2040 * y + 1.0570 * z)
    c = [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in lin]
    return "#" + "".join(f"{max(0, min(255, round(v * 255))):02X}" for v in c)


def rampa(a: str = ROJO, b: str = TINTE, n: int = 10) -> list[str]:
    la, lb = _lab(a), _lab(b)
    return [_hex(*(la[j] + (lb[j] - la[j]) * i / (n - 1) for j in range(3))) for i in range(n)]


DECILES = rampa()


def ilsis_v1(clave: str) -> pl.DataFrame:
    e = ETAPAS[clave]
    valores = insumos.hoja(e.archivo, e.hoja_final).slice(0, N_SCA)[f"{COLUMNAS_V1[clave]}__num"]
    return calculo.ordenar(insumos.universo(e).select("cod_sca").with_columns(ilsis=valores))


def grupos_pobreza(df: pl.DataFrame) -> pl.Series:
    d = calculo.ordenar(df.select("cod_sca", "decil", "sisben_ab"), "sisben_ab", "pob_")
    return d.select(pl.when(pl.col("decil").is_between(1, 3) & pl.col("pob_decil").is_between(4, 8))
                    .then(pl.lit("ILSIS alto, concentración intermedia"))
                    .when(pl.col("pob_decil").is_between(1, 3) & pl.col("decil").is_between(4, 7))
                    .then(pl.lit("Concentración alta, ILSIS intermedio"))
                    .alias("grupo_pobreza"))["grupo_pobreza"]


def _cifra(x: float, dec: int = 0) -> str:
    return f"{x:,.{dec}f}".replace(",", "§").replace(".", ",").replace("§", ".")


def tabla_mapas(res, intermedio: dict[str, pl.DataFrame]) -> tuple[pl.DataFrame, dict]:
    tabla = None
    cifras: dict = {}
    for k, df in res.etapas.items():
        v1 = ilsis_v1(k)
        cols = [pl.col("cod_sca"), pl.col("decil").alias(f"{k}_decil_v2"), pl.col("orden").alias(f"{k}_orden_v2"),
                pl.col("ilsis_100").alias(f"{k}_ilsis_v2"), pl.col("eficiencia_decil").alias(f"{k}_eficiencia_decil"),
                pl.col("equidad_decil").alias(f"{k}_equidad_decil")]
        if k == "inmediatez":
            cols += [pl.col(f"disponible_{t}").alias(f"{k}_arriendo_{t}") for t in "abcd"]
        if k == "integracion":
            cols += [pl.col("pimi").alias(f"{k}_pimi")]
        t = (df.select(cols)
             .join(v1.select("cod_sca", pl.col("decil").alias(f"{k}_decil_v1"), pl.col("orden").alias(f"{k}_orden_v1"),
                             (pl.col("ilsis") * 100).alias(f"{k}_ilsis_v1")), on="cod_sca")
             .join(intermedio[k].select("cod_sca", pl.col("decil").alias(f"{k}_decil_intermedio")), on="cod_sca"))
        cambio = pl.col(f"{k}_decil_v1").cast(pl.Int16) - pl.col(f"{k}_decil_v2").cast(pl.Int16)
        t = t.with_columns(cambio.alias(f"{k}_cambio_decil"),
                           pl.when(cambio > 0).then(pl.lit("Sube")).when(cambio < 0).then(pl.lit("Baja"))
                           .otherwise(pl.lit("Mismo decil")).alias(f"{k}_cambio"))
        if k == "integracion":
            t = t.with_columns(grupos_pobreza(df).alias(f"{k}_grupo_pobreza"))
        tabla = t if tabla is None else tabla.join(t, on="cod_sca")
        n = t.height
        cambian = int((t[f"{k}_cambio"] != "Mismo decil").sum())
        comun = int(((t[f"{k}_decil_v1"] == 1) & (t[f"{k}_decil_v2"] == 1)).sum())
        cifras[k] = {"nombre": ETAPAS[k].nombre, "n": _cifra(n), "cambian": _cifra(cambian),
                     "pct_cambian": _cifra(100 * cambian / n) + "%",
                     "suben": _cifra((t[f"{k}_cambio"] == "Sube").sum()),
                     "bajan": _cifra((t[f"{k}_cambio"] == "Baja").sum()),
                     "decil1_comun": _cifra(comun), "decil1_v2": _cifra((t[f"{k}_decil_v2"] == 1).sum())}
    return tabla, cifras


@cronometrado
def escribir(res, p: Parametros | None = None) -> dict[str, str]:
    p = p or res.parametros
    destino = p.dir_salidas / "mapas"
    destino.mkdir(parents=True, exist_ok=True)
    intermedio = {}
    if p.origen == "interior":
        from .flujo import ejecutar
        r = ejecutar(dataclasses.replace(p, origen="centroide"), escribir=False)
        intermedio = r.etapas
    else:
        intermedio = res.etapas
    tabla, cifras = tabla_mapas(res, intermedio)

    s = geo._leer(p.ruta_sectores).to_crs(p.crs)
    cod = [c for c in s.columns if c.upper() == "SCACODIGO"][0]
    s = gpd.GeoDataFrame({"cod_sca": s[cod].astype("int64")}, geometry=s.geometry.make_valid(), crs=p.crs)
    nombres = insumos.universo(ETAPAS["inmediatez"]).select("cod_sca", "nombre_sca", "localidad")
    datos = nombres.join(tabla, on="cod_sca").with_columns(universo=pl.lit(True)).to_pandas()
    capa = s.merge(datos, on="cod_sca", how="left")
    capa["universo"] = capa["universo"].fillna(False).astype(bool)
    loc = capa[capa["universo"]].dissolve(by="localidad", as_index=False)[["localidad", "geometry"]]
    ruta = destino / GPKG
    ruta.unlink(missing_ok=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        capa.to_file(ruta, layer="sectores", driver="GPKG")
        loc.to_file(ruta, layer="localidades", driver="GPKG")
    estilo = {"deciles": DECILES, "versiones": VERSIONES, "cifras": cifras,
              "colores": {"ink": INK, "text2": TEXT2, "label": LABEL, "rule": RULE, "paper": PAPER, "rojo": ROJO,
                          "gris": GRIS, "amarillo": AMARILLO, "gris_tinte": GRIS_TINTE, "gris_lavado": GRIS_LAVADO}}
    (destino / "estilo_mapas.json").write_text(json.dumps(estilo, ensure_ascii=False, indent=1), encoding="utf-8")
    pngs = imagenes(capa, loc, destino / "png")
    log.info("mapas: %s con %d sectores y %d localidades; %d imágenes", GPKG, len(capa), len(loc), pngs)
    from . import visor
    return {"mapas": f"mapas/{GPKG}", "imagenes": f"mapas/png ({pngs})",
            **visor.escribir(res, capa, loc, p.dir_salidas / "visor")}


def imagenes(capa: gpd.GeoDataFrame, loc: gpd.GeoDataFrame, destino) -> int:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    destino.mkdir(parents=True, exist_ok=True)
    urbano = capa[capa["universo"]]
    x0, y0, x1, y1 = loc.total_bounds
    aspecto = (y1 - y0) / (x1 - x0)

    def dibujar(colores, nombre, ancho=5.0):
        fig, ax = plt.subplots(figsize=(ancho, ancho * aspecto))
        urbano.plot(ax=ax, color=colores.fillna(GRIS_LAVADO).loc[urbano.index], edgecolor=PAPER, linewidth=0.12)
        loc.boundary.plot(ax=ax, color=LABEL, linewidth=0.45)
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.set_axis_off()
        ax.set_aspect("equal")
        fig.subplots_adjust(0, 0, 1, 1)
        fig.savefig(destino / f"{nombre}.png", dpi=300, transparent=True)
        plt.close(fig)

    def por_decil(col, filtro=None):
        c = capa[col].map(lambda d: DECILES[int(d) - 1] if d == d and d is not None else None)
        return c if filtro is None else c.where(capa[filtro].fillna(False).astype(bool))

    n = 0
    for k in ETAPAS:
        for v in VERSIONES:
            dibujar(por_decil(f"{k}_decil_{v}"), f"{k}_{v}")
            n += 1
        for dim in ("eficiencia", "equidad"):
            dibujar(por_decil(f"{k}_{dim}_decil"), f"{k}_{dim}")
            n += 1
        dibujar(capa[f"{k}_cambio"].map({"Sube": ROJO, "Baja": AMARILLO, "Mismo decil": GRIS_TINTE}), f"{k}_cambio")
        n += 1
    for t in "abcd":
        dibujar(por_decil("inmediatez_decil_v2", f"inmediatez_arriendo_{t}"), f"inmediatez_arriendo_{t}", 3.2)
        n += 1
    dibujar(por_decil("integracion_decil_v2", "integracion_pimi"), "integracion_pimi")
    dibujar(capa["integracion_grupo_pobreza"].map({"ILSIS alto, concentración intermedia": ROJO,
                                                   "Concentración alta, ILSIS intermedio": AMARILLO}),
            "integracion_pobreza")
    return n + 2
