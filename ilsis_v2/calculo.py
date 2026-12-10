from __future__ import annotations

import math

import numpy as np
import polars as pl

from . import controles, insumos
from .config import PONDERACIONES, Etapa, Parametros, Ponderacion
from .controles import Bitacora
from .errores import ErrorInsumo
from .registro import obtener_logger

log = obtener_logger(__name__)
COMPONENTES = ("seguridad", "servicios", "eficiencia", "equidad", "ilsis")


def _redondeo_sig(x: float, cifras: int) -> float:
    if x == 0 or not math.isfinite(x):
        return x
    return round(x, cifras - 1 - int(math.floor(math.log10(abs(x)))))


def percentil(valores: pl.Series, p: float, metodo: str, cifras: int) -> float:
    x = valores.drop_nulls().to_numpy()
    if not len(x):
        raise ErrorInsumo(f"variable {valores.name} sin valores")
    return _redondeo_sig(float(np.percentile(x, p, method=metodo)), cifras)


def estadisticos(df: pl.DataFrame, etapa: Etapa, p: Parametros) -> pl.DataFrame:
    filas = []
    for v in etapa.variables:
        s = df[v.clave]
        fila = {"clave": v.clave, "norma": v.norma, "MIN": float(s.min()), "MAX": float(s.max())}
        for q in (50, 75, 90):
            fila[f"P{q}"] = percentil(s, q, p.metodo_percentil, p.cifras_percentil)
        filas.append(fila)
    return pl.DataFrame(filas)


def expr_norma(clave: str, norma: str, e: dict) -> pl.Expr:
    x = pl.col(clave)
    mn, mx = e["MIN"], e["MAX"]
    if norma == "inv_max":
        return (x - mx) / (mn - mx)
    ref = e["P" + norma[-2:]]
    if norma.startswith("inv_"):
        z = (x - ref) / (mn - ref)
        return pl.when(z < 0).then(0.0).otherwise(z)
    if norma.startswith("dir_"):
        z = (x - mn) / (ref - mn)
        return pl.when(z > 1).then(1.0).otherwise(z)
    raise ValueError(f"norma desconocida: {norma}")


def normalizar(df: pl.DataFrame, etapa: Etapa, est: pl.DataFrame) -> pl.DataFrame:
    tabla = {r["clave"]: r for r in est.iter_rows(named=True)}
    return df.with_columns([expr_norma(v.clave, v.norma, tabla[v.clave]).alias(f"n_{v.clave}")
                            for v in etapa.variables])


def agregar(df: pl.DataFrame, pond: Ponderacion) -> pl.DataFrame:
    for c in pond.componentes:
        terminos = [pl.col(t) * w for t, w in c.terminos]
        df = df.with_columns((pl.sum_horizontal(terminos) / c.divisor).alias(c.nombre))
    return df


def ordenar(df: pl.DataFrame, columna: str = "ilsis", prefijo: str = "") -> pl.DataFrame:
    flotante = df[columna].dtype.is_float()
    valor = pl.col(columna).fill_nan(None) if flotante else pl.col(columna)
    n = int(df.select(valor.count()).item())
    if n == 0:
        raise ValueError(f"{columna}: sin valores para ordenar")
    orden = valor.rank(method="ordinal", descending=True).cast(pl.Int32)
    # Decil en aritmética entera: con flotantes, orden / (n / 10) puede dar un decil 11
    return df.with_columns(orden.alias(f"{prefijo}orden")).with_columns(
        ((pl.col(f"{prefijo}orden") * 10 + n - 1) // n).cast(pl.Int8).alias(f"{prefijo}decil"))


def insumos_con_distancias(etapa: Etapa, distancias: pl.DataFrame, bitacora: Bitacora) -> pl.DataFrame:
    bruto = insumos.tabla_insumos(etapa)
    controles.tamano_universo(bitacora, bruto, f"{etapa.clave}.insumos")
    controles.llave_unica(bitacora, bruto, f"{etapa.clave}.insumos")
    claves = [v.clave for v in etapa.variables if v.clave in distancias.columns]
    controles.universo_completo(bitacora, distancias, f"{etapa.clave}.distancias", bruto["cod_sca"])
    bruto = (bruto.drop(claves)
             .join(distancias.select("cod_sca", *claves), on="cod_sca", how="left", maintain_order="left")
             .select(bruto.columns))
    log.info("%s: %d variables, %d medidas caminando", etapa.clave, len(etapa.variables), len(claves))
    controles.sin_nulos(bitacora, bruto, [v.clave for v in etapa.variables], f"{etapa.clave}.insumos")
    return bruto


def calcular_etapa(etapa: Etapa, distancias: pl.DataFrame, p: Parametros,
                   bitacora: Bitacora | None = None) -> tuple[pl.DataFrame, pl.DataFrame]:
    b = bitacora or Bitacora()
    pond = PONDERACIONES[etapa.clave]
    controles.ponderacion(b, etapa, pond)
    bruto = insumos_con_distancias(etapa, distancias, b)
    est = estadisticos(bruto, etapa, p)
    controles.percentil_mayor_que_minimo(b, est, etapa)
    df = agregar(normalizar(bruto, etapa, est), pond)
    controles.rango_unitario(b, df, [f"n_{v.clave}" for v in etapa.variables], f"{etapa.clave}.normalizadas")
    # Holgura de 2·10⁻⁴: los pesos de equidad de integración local suman 1,0002 en el libro original
    controles.rango_unitario(b, df, list(COMPONENTES), f"{etapa.clave}.componentes", tol=2e-4)
    df = (ordenar(df, "eficiencia", "eficiencia_").pipe(ordenar, "equidad", "equidad_").pipe(ordenar)
          .with_columns(ilsis_100=pl.col("ilsis") * 100))
    controles.orden_y_deciles(b, df, etapa.clave)
    if etapa.clave == "inmediatez":
        df = df.join(insumos.arriendo(etapa), on="cod_sca", how="left", maintain_order="left")
    if etapa.clave == "integracion":
        df = (df.join(insumos.pimi(etapa), on="cod_sca", how="left", maintain_order="left")
              .with_columns(pl.col("pimi").fill_null(False)))
    controles.llave_unica(b, df, f"{etapa.clave}.resultado")
    log.info("%s: ILSIS %.1f–%.1f; decil 1 con %d sectores", etapa.clave, df["ilsis_100"].min(),
             df["ilsis_100"].max(), int((df["decil"] == 1).sum()))
    return df, est
