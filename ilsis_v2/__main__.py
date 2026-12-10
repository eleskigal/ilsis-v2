from __future__ import annotations

import argparse
import logging
import sys
import warnings
from datetime import datetime

from .config import VERSION, Parametros
from .errores import ErrorILSIS
from .flujo import ejecutar, escribir_manifiesto
from .registro import configurar_registro


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ilsis_v2", add_help=False,
                                 description=f"Calcula el ILSIS V2 {VERSION} (distancias caminando).")
    ap.add_argument("--ayuda", "-h", action="help", help="muestra esta ayuda")
    ap.add_argument("--origen", choices=["interior", "centroide"], default="interior",
                    help="punto de partida de las distancias (por defecto, interior)")
    ap.add_argument("--cruces", choices=["ninguno", "locales", "todos"], default="locales",
                    help="cruces sin nodo que se unen al reparar la malla")
    ap.add_argument("--sin-cache", action="store_true", help="recalcula las distancias aunque haya caché")
    ap.add_argument("--sin-mapas", action="store_true", help="no genera la capa de mapas ni las imágenes")
    ap.add_argument("--nivel", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    a = ap.parse_args(argv)
    p = Parametros(origen=a.origen, cruces=a.cruces, usar_cache=not a.sin_cache)
    log = configurar_registro(a.nivel, p.dir_salidas / "registros" / f"ilsis_v2_{datetime.now():%Y%m%d_%H%M%S}.log")
    logging.captureWarnings(True)
    for h in log.handlers:
        logging.getLogger("py.warnings").addHandler(h)
    warnings.simplefilter("default")
    try:
        res = ejecutar(p)
        if not a.sin_mapas:
            from . import mapas
            res.archivos.update(mapas.escribir(res))
            escribir_manifiesto(res, p.dir_salidas / "ILSIS_V2_manifiesto.json")
    except ErrorILSIS as exc:
        log.error("%s", exc)
        return 1
    for k, v in res.archivos.items():
        log.info("salida %s: %s", k, v)
    return 0


if __name__ == "__main__":
    sys.exit(main())
