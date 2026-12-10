from __future__ import annotations

from functools import lru_cache

import polars as pl
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .config import DIR_LIBROS, LLAVE_HOJA, N_SCA, Etapa
from .errores import ErrorInsumo


def _es_num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


@lru_cache(maxsize=8)
def leer_libro(archivo: str) -> dict[str, tuple[tuple, ...]]:
    ruta = DIR_LIBROS / archivo
    if not ruta.exists():
        raise ErrorInsumo(f"no existe el libro {ruta}")
    wb = load_workbook(ruta, read_only=True, data_only=True)
    libro = {ws.title: tuple(ws.iter_rows(values_only=True)) for ws in wb.worksheets}
    wb.close()
    return libro


def hoja(archivo: str, nombre: str) -> pl.DataFrame:
    filas = leer_libro(archivo)[nombre][1:]
    ancho = max((len(f) for f in filas), default=0)
    datos: dict[str, pl.Series] = {}
    for j in range(ancho):
        col = [f[j] if j < len(f) else None for f in filas]
        letra = get_column_letter(j + 1)
        datos[f"{letra}__num"] = pl.Series([float(x) if _es_num(x) else None for x in col], dtype=pl.Float64)
        datos[f"{letra}__txt"] = pl.Series([None if x is None else str(x) for x in col], dtype=pl.String)
    return pl.DataFrame(datos)


def universo(etapa: Etapa) -> pl.DataFrame:
    filas = leer_libro(etapa.archivo)[etapa.hoja_final][1 : N_SCA + 1]
    df = pl.DataFrame({
        "fila_excel": list(range(2, N_SCA + 2)),
        "cod_sca": [int(f[0]) for f in filas],
        "cod_sca_txt": [str(f[1]).zfill(6) for f in filas],
        "nombre_sca": [str(f[2]).strip() for f in filas],
        "cod_localidad": [int(f[3]) for f in filas],
        "localidad": [str(f[4]).strip() for f in filas],
    })
    if df["cod_sca"].n_unique() != N_SCA:
        raise ErrorInsumo(f"{etapa.clave}: hay códigos de SCa repetidos en el universo")
    return df


def insumo(etapa: Etapa, nombre_hoja: str, columna: str) -> pl.DataFrame:
    if nombre_hoja == "PRINCIPAL":
        vals = hoja(etapa.archivo, etapa.hoja_final).slice(0, N_SCA)[f"{columna}__num"]
        return universo(etapa).select("cod_sca").with_columns(valor=vals)
    llave = LLAVE_HOJA[nombre_hoja]
    return (
        hoja(etapa.archivo, nombre_hoja)
        .select(cod_sca=pl.col(f"{llave}__num").cast(pl.Int64, strict=False), valor=pl.col(f"{columna}__num"))
        .drop_nulls("cod_sca")
        .unique(subset="cod_sca", keep="first", maintain_order=True)
    )


def tabla_insumos(etapa: Etapa) -> pl.DataFrame:
    df = universo(etapa)
    for v in etapa.variables:
        df = df.join(insumo(etapa, v.hoja, v.columna).rename({"valor": v.clave}), on="cod_sca",
                     how="left", maintain_order="left")
    return df


def tipologias(etapa: Etapa) -> dict[str, float]:
    """Montos mensuales de las tipologías de ayuda de arriendo (A a D) de la hoja BLOQUEOARRIENDO."""
    h = hoja(etapa.archivo, "BLOQUEOARRIENDO")
    return {t.strip().lower(): float(v) for t, v in h.select(t=pl.col("N__txt"), v=pl.col("O__num")).drop_nulls().iter_rows()}


def arriendo(etapa: Etapa) -> pl.DataFrame:
    h = hoja(etapa.archivo, "BLOQUEOARRIENDO")
    ipc = h.select(anio=pl.col("J__num"), ipc=pl.col("K__num")).drop_nulls()
    factor = float(ipc.filter(pl.col("anio") >= 2022).select((1 + pl.col("ipc") / 100).product()).item())
    tipos = h.select(t=pl.col("N__txt"), v=pl.col("O__num")).drop_nulls()
    arr = (h.select(cod_sca=pl.col("A__num").cast(pl.Int64, strict=False), arriendo_2021=pl.col("C__num"))
           .drop_nulls("cod_sca").unique("cod_sca", keep="first", maintain_order=True)
           .with_columns(arriendo_2026=pl.col("arriendo_2021") * factor))
    return arr.with_columns(
        [(pl.col("arriendo_2026") <= v).alias(f"disponible_{t.strip().lower()}") for t, v in tipos.iter_rows()])


def pimi(etapa: Etapa) -> pl.DataFrame:
    return (hoja(etapa.archivo, "PIMI").select(cod_sca=pl.col("A__num").cast(pl.Int64, strict=False))
            .drop_nulls().unique().with_columns(pimi=pl.lit(True)))
