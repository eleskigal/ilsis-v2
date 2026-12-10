from __future__ import annotations

import functools
import logging
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import ParamSpec, TypeVar

NOMBRE = "ilsis_v2"
FORMATO = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
FORMATO_FECHA = "%Y-%m-%d %H:%M:%S"

logging.getLogger(NOMBRE).addHandler(logging.NullHandler())

P = ParamSpec("P")
R = TypeVar("R")


def obtener_logger(modulo: str | None = None) -> logging.Logger:
    return logging.getLogger(NOMBRE if not modulo else f"{NOMBRE}.{modulo.rsplit('.', 1)[-1]}")


def configurar_registro(nivel: int | str = logging.INFO, archivo: Path | None = None) -> logging.Logger:
    raiz = logging.getLogger(NOMBRE)
    raiz.setLevel(nivel)
    formato = logging.Formatter(FORMATO, FORMATO_FECHA)
    for h in list(raiz.handlers):
        if not isinstance(h, logging.NullHandler):
            raiz.removeHandler(h)
            h.close()
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    consola = logging.StreamHandler(sys.stderr)
    consola.setFormatter(formato)
    raiz.addHandler(consola)
    if archivo is not None:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(archivo, encoding="utf-8")
        fh.setFormatter(formato)
        raiz.addHandler(fh)
    raiz.propagate = False
    return raiz


def cronometrado(func: Callable[P, R]) -> Callable[P, R]:
    log = obtener_logger(func.__module__)

    @functools.wraps(func)
    def envoltura(*args: P.args, **kwargs: P.kwargs) -> R:
        log.debug("inicio: %s", func.__name__)
        t0 = time.perf_counter()
        try:
            resultado = func(*args, **kwargs)
        except Exception:
            log.exception("falló %s tras %.1f s", func.__name__, time.perf_counter() - t0)
            raise
        log.info("%s terminado en %.1f s", func.__name__, time.perf_counter() - t0)
        return resultado

    return envoltura
