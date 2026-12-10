from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import polars as pl
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, Side
from openpyxl.utils import get_column_letter

from .config import ETAPAS
from .errores import ErrorInsumo
from .registro import cronometrado, obtener_logger

if TYPE_CHECKING:
    from .flujo import ResultadoV2

log = obtener_logger(__name__)
LIBRO = "ILSIS_V2.xlsx"
INK, TEXT2, LABEL, RULE = "2C2A25", "4A4A42", "6B6659", "D8D0C7"
FUENTE = ("Fuente: elaboración propia con los libros ILSIS de la Consejería de Paz, Víctimas y Reconciliación "
          "(insumos de Datos Bogotá, SDM, SDDE, NUSE–SDSCJ, Sisbén y UARIV), 2026 (dato preliminar).")
FUENTE_NOTA = ("Distancias caminando por la malla vial integral de Bogotá (2024), reparada, desde un punto "
               "dentro de cada sector catastral (UAECD v12.22).")
COLUMNAS = [
    ("orden", "Orden", "0"), ("decil", "Decil", "0"), ("cod_sca_txt", "Código SCa", "@"),
    ("nombre_sca", "Sector catastral", "@"), ("localidad", "Localidad", "@"),
    ("ilsis_100", "ILSIS (0–100)", "0.0"), ("eficiencia", "Eficiencia", "0.000"),
    ("equidad", "Equidad", "0.000"), ("seguridad", "Seguridad", "0.000"), ("servicios", "Servicios", "0.000"),
]


def _tabla(ws, df: pl.DataFrame, cols: list[tuple[str, str, str]], fila0: int) -> int:
    borde = Border(bottom=Side(style="thin", color=RULE))
    for j, (_, et, fmt) in enumerate(cols, start=1):
        c = ws.cell(fila0, j, et)
        c.font = Font(name="Oswald", size=10, color=LABEL)
        c.border = Border(bottom=Side(style="thin", color=INK))
        c.alignment = Alignment(horizontal="left" if fmt == "@" else "right", vertical="center", wrap_text=True)
    for i, fila in enumerate(df.select([c for c, _, _ in cols]).iter_rows(), start=fila0 + 1):
        for j, (v, (_, _, fmt)) in enumerate(zip(fila, cols), start=1):
            c = ws.cell(i, j, v)
            c.font = Font(name="Montserrat", size=10, color=TEXT2)
            c.number_format = fmt
            c.border = borde
            if fmt != "@":
                c.alignment = Alignment(horizontal="right")
    ws.freeze_panes = ws.cell(fila0 + 1, 1)
    return fila0 + df.height + 1


def agregar_hoja(ruta: Path, nombre: str, numero: int, titulo: str, df: pl.DataFrame,
                 cols: list[tuple[str, str, str]], nota: str) -> None:
    if ruta.exists():
        wb = load_workbook(ruta)
    else:
        wb = Workbook()
        wb.remove(wb.active)
    ws = wb.create_sheet(nombre)
    ws.cell(1, 1, f"Tabla {numero}").font = Font(name="Montserrat", bold=True, size=11, color=INK)
    ws.cell(2, 1, titulo).font = Font(name="Montserrat", italic=True, size=11, color=INK)
    fin = _tabla(ws, df, cols, 4)
    for k, texto in enumerate((nota, FUENTE), start=1):
        ws.cell(fin + k, 1, texto).font = Font(name="Montserrat", size=8, color=LABEL)
    for j, (clave, _, fmt) in enumerate(cols, start=1):
        n = 7 if clave == "nombre_sca" else 4 if fmt == "@" else 3
        ws.column_dimensions[get_column_letter(j)].width = n * 4.5
    wb.save(ruta)


def _si_no(df: pl.DataFrame, cols: list[str]) -> pl.DataFrame:
    return df.with_columns([pl.when(pl.col(c)).then(pl.lit("Sí")).otherwise(pl.lit("No")).alias(c) for c in cols])


@cronometrado
def escribir(res: ResultadoV2) -> dict[str, str]:
    p = res.parametros
    p.dir_salidas.mkdir(parents=True, exist_ok=True)
    archivos: dict[str, str] = {}
    for k, df in res.etapas.items():
        ruta = p.dir_salidas / f"ilsis_v2_{k}.parquet"
        df.write_parquet(ruta)
        res.estadisticos[k].write_parquet(p.dir_salidas / f"estadisticos_v2_{k}.parquet")
        archivos[f"parquet_{k}"] = ruta.name
    destino = p.dir_salidas / LIBRO
    libro = destino.with_name("~" + LIBRO)
    libro.unlink(missing_ok=True)

    n = 1
    resumen = pl.DataFrame([{
        "etapa": ETAPAS[k].nombre, "sectores": df.height, "min": float(df["ilsis_100"].min()),
        "mediana": float(df["ilsis_100"].median()), "max": float(df["ilsis_100"].max()),
        "decil1_min": float(df.filter(pl.col("decil") == 1)["ilsis_100"].min()),
    } for k, df in res.etapas.items()])
    agregar_hoja(libro, "Resumen", n, "ILSIS V2: distribución del puntaje por etapa", resumen,
                 [("etapa", "Etapa", "@"), ("sectores", "Sectores catastrales", "0"),
                  ("min", "Mínimo", "0.0"), ("mediana", "Mediana", "0.0"), ("max", "Máximo", "0.0"),
                  ("decil1_min", "Puntaje mínimo del decil 1", "0.0")],
                 "Nota. Puntaje de 0 a 100. " + FUENTE_NOTA)
    for k, df in res.etapas.items():
        n += 1
        e = ETAPAS[k]
        cols = list(COLUMNAS)
        if k == "inmediatez":
            cols += [(f"disponible_{t}", f"Arriendo {t.upper()}", "@") for t in "abcd"]
            df = _si_no(df, [f"disponible_{t}" for t in "abcd"])
        if k == "integracion":
            cols += [("pimi", "PIMI", "@")]
            df = _si_no(df, ["pimi"])
        agregar_hoja(libro, e.nombre[:31], n, f"ILSIS V2 por sector catastral, etapa de {e.nombre.lower()}",
                     df.sort("orden"), cols,
                     "Nota. Orden 1 = mayor puntaje; el decil 1 agrupa los 110 sectores con mejor ILSIS. "
                     "Eficiencia, equidad, seguridad y servicios van de 0 a 1. " + FUENTE_NOTA)
    n += 1
    agregar_hoja(libro, "Distancias", n, "Recorrido a pie frente a la línea recta por servicio",
                 res.diagnostico.sort("razon_mediana", descending=True),
                 [("variable", "Variable", "@"), ("n_destinos", "Destinos", "0"),
                  ("razon_mediana", "Razón mediana caminando / recta", "0.00"),
                  ("dif_mediana_m", "Diferencia mediana (m)", "0"), ("dif_p90_m", "Diferencia P90 (m)", "0")],
                 "Nota. Razón calculada en los sectores que no están dentro de un polígono de destino. "
                 + FUENTE_NOTA)
    n += 1
    agregar_hoja(libro, "Controles", n, "Controles de calidad de la corrida", res.bitacora.como_tabla()
                 .with_columns(superado=pl.when(pl.col("superado")).then(pl.lit("Sí")).otherwise(pl.lit("No"))),
                 [("ambito", "Ámbito", "@"), ("control", "Control", "@"), ("superado", "Superado", "@"),
                  ("severidad", "Severidad", "@"), ("detalle", "Detalle", "@")],
                 "Nota. Un control bloqueante fallido detiene la corrida; los avisos se registran y la corrida "
                 "continúa.")
    try:
        libro.replace(destino)
    except PermissionError as exc:
        raise ErrorInsumo(f"no se puede reemplazar {destino.name}: ciérrelo en Excel y vuelva a correr "
                          f"(la versión nueva quedó en {libro.name})") from exc
    archivos["excel"] = LIBRO
    log.info("libro %s con %d hojas", LIBRO, n)
    return archivos
