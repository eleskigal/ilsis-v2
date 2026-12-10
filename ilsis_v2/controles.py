from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Literal

import numpy as np
import polars as pl

from .config import N_SCA, Etapa, Ponderacion
from .errores import ErrorControl
from .registro import obtener_logger

log = obtener_logger(__name__)
Severidad = Literal["bloqueante", "aviso"]
MAX_EJEMPLOS = 5


@dataclass(frozen=True)
class Resultado:
    control: str
    ambito: str
    superado: bool
    severidad: Severidad
    detalle: str


@dataclass
class Bitacora:
    resultados: list[Resultado] = field(default_factory=list)

    def registrar(self, control: str, ambito: str, superado: bool, detalle: str,
                  severidad: Severidad = "bloqueante") -> Resultado:
        r = Resultado(control, ambito, bool(superado), severidad, detalle)
        self.resultados.append(r)
        if superado:
            log.debug("control superado · %s · %s · %s", ambito, control, detalle)
        elif severidad == "aviso":
            log.warning("aviso · %s · %s · %s", ambito, control, detalle)
        else:
            log.error("control fallido · %s · %s · %s", ambito, control, detalle)
            raise ErrorControl(f"{ambito} · {control}", detalle)
        return r

    @property
    def avisos(self) -> list[Resultado]:
        return [r for r in self.resultados if not r.superado and r.severidad == "aviso"]

    @property
    def fallidos(self) -> list[Resultado]:
        return [r for r in self.resultados if not r.superado and r.severidad == "bloqueante"]

    def incorporar(self, resultados: list[dict], sufijo: str = "") -> None:
        for r in resultados:
            self.resultados.append(Resultado(r["control"], r["ambito"] + sufijo, r["superado"], r["severidad"],
                                             r["detalle"]))

    def resumen(self) -> dict:
        return {"controles": len(self.resultados), "superados": sum(r.superado for r in self.resultados),
                "avisos": len(self.avisos), "fallidos": len(self.fallidos)}

    def como_lista(self) -> list[dict]:
        return [asdict(r) for r in self.resultados]

    def como_tabla(self) -> pl.DataFrame:
        return pl.DataFrame(self.como_lista(), schema={"control": pl.String, "ambito": pl.String,
                                                       "superado": pl.Boolean, "severidad": pl.String,
                                                       "detalle": pl.String})


def _ejemplos(valores) -> str:
    v = list(valores)
    return ", ".join(map(str, v[:MAX_EJEMPLOS])) + (" …" if len(v) > MAX_EJEMPLOS else "")


def ponderacion(b: Bitacora, etapa: Etapa, pond: Ponderacion, tol: float = 1e-9) -> None:
    for c in pond.componentes:
        if c.nombre == "servicios":
            continue
        s = c.suma_pesos()
        b.registrar("pesos suman 1", f"{etapa.clave}.{c.nombre}", abs(s - 1) <= tol,
                    f"suma = {s:.6f}", severidad="aviso" if abs(s - 1) < 1e-3 else "bloqueante")
    claves = {f"n_{v.clave}" for v in etapa.variables}
    previos: set[str] = set()
    for c in pond.componentes:
        faltan = [t for t, _ in c.terminos if t not in claves and t not in previos]
        b.registrar("términos definidos", f"{etapa.clave}.{c.nombre}", not faltan,
                    f"sin definir: {_ejemplos(faltan)}" if faltan else "todos definidos")
        previos.add(c.nombre)


def llave_unica(b: Bitacora, df: pl.DataFrame, ambito: str, llave: str = "cod_sca") -> None:
    rep = df.filter(pl.col(llave).is_duplicated())[llave].unique().to_list()
    b.registrar("llave única", ambito, not rep, f"{len(rep)} códigos repetidos: {_ejemplos(rep)}" if rep
                else f"{df.height:,} filas, {llave} único".replace(",", "."))


def universo_completo(b: Bitacora, df: pl.DataFrame, ambito: str, universo: pl.Series) -> None:
    faltan = sorted(set(universo.to_list()) - set(df["cod_sca"].to_list()))
    b.registrar("cubre el universo", ambito, not faltan,
                f"faltan {len(faltan)} de {universo.len()} SCa: {_ejemplos(faltan)}" if faltan
                else f"los {universo.len()} SCa del universo están presentes")


def tamano_universo(b: Bitacora, df: pl.DataFrame, ambito: str, n: int = N_SCA) -> None:
    b.registrar("tamaño del universo", ambito, df.height == n, f"{df.height} filas; se esperaban {n}")


def sin_nulos(b: Bitacora, df: pl.DataFrame, columnas: list[str], ambito: str) -> None:
    nulos = {c: n for c in columnas
             if (n := df[c].null_count() + (df[c].is_nan().sum() if df[c].dtype.is_float() else 0))}
    b.registrar("sin nulos", ambito, not nulos,
                f"columnas con nulos: {nulos}" if nulos else f"{len(columnas)} columnas completas")


def distancias_validas(b: Bitacora, df: pl.DataFrame, columnas: list[str], ambito: str) -> None:
    malos = {}
    for c in columnas:
        x = df[c].to_numpy().astype(float)
        n = int((~np.isfinite(x)).sum() + (x < 0).sum())
        if n:
            malos[c] = n
    b.registrar("distancias finitas y ≥ 0", ambito, not malos,
                f"valores inválidos por variable: {malos}" if malos else f"{len(columnas)} variables válidas")


def caminando_no_menor_que_recta(b: Bitacora, d_red: np.ndarray, d_recta: np.ndarray, ambito: str,
                                 tol: float = 1e-6) -> None:
    n = int((d_red < d_recta - tol).sum())
    b.registrar("caminando ≥ línea recta", ambito, n == 0, f"{n} sectores con recorrido menor que la recta")


def ajuste_a_la_recta(b: Bitacora, ajustados: np.ndarray, ambito: str, max_prop: float = 0.05) -> None:
    n, tot = int(ajustados.sum()), len(ajustados)
    b.registrar("recorrido ajustado a la recta", ambito, n <= max_prop * tot,
                f"{n} de {tot} sectores ({100 * n / max(tot, 1):.1f}%)", severidad="aviso")


def percentil_mayor_que_minimo(b: Bitacora, est: pl.DataFrame, etapa: Etapa) -> None:
    malos = []
    for r in est.iter_rows(named=True):
        ref = r["MAX"] if r["norma"] == "inv_max" else r["P" + r["norma"][-2:]]
        if not math.isfinite(ref) or math.isclose(ref, r["MIN"]):
            malos.append(r["clave"])
    b.registrar("corte distinto del mínimo", etapa.clave, not malos,
                f"variables con corte = mínimo: {_ejemplos(malos)}" if malos else "todos los cortes válidos")


def rango_unitario(b: Bitacora, df: pl.DataFrame, columnas: list[str], ambito: str, tol: float = 1e-9) -> None:
    fuera = {}
    for c in columnas:
        s = df[c]
        malos = (s < -tol) | (s > 1 + tol) | s.is_null()
        if s.dtype.is_float():
            malos = malos | s.is_nan()
        n = int(malos.fill_null(True).sum())
        if n:
            fuera[c] = n
    b.registrar("valores en [0, 1]", ambito, not fuera,
                f"fuera de rango: {fuera}" if fuera else f"{len(columnas)} columnas en rango")


def orden_y_deciles(b: Bitacora, df: pl.DataFrame, ambito: str) -> None:
    n = df.height
    b.registrar("orden 1…n sin huecos", ambito, sorted(df["orden"].to_list()) == list(range(1, n + 1)),
                f"{n} puestos")
    tam = df.group_by("decil").len().sort("decil")["len"].to_list()
    b.registrar("diez deciles", ambito, len(tam) == 10 and max(tam) - min(tam) <= 1, f"tamaños: {tam}")
    s = df.sort("orden")["ilsis"].to_numpy()
    b.registrar("orden coherente con el puntaje", ambito, bool((np.diff(s) <= 0).all()),
                "puntaje no creciente según el puesto")
