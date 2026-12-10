from __future__ import annotations

import dataclasses
import warnings
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import polars as pl

from . import controles
from .config import DIR_DESTINOS, Parametros
from .controles import Bitacora
from .errores import ErrorInsumo
from .registro import cronometrado, obtener_logger

log = obtener_logger(__name__)
Filtro = Callable[[gpd.GeoDataFrame], gpd.GeoDataFrame]


@dataclass(frozen=True)
class Capa:
    archivo: Path
    filtro: Filtro | None = None


def _uo(patron: str, solo_operando: bool = False) -> Filtro:
    def f(uo: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
        m = uo["OSSSimbol"].str.contains(patron, case=False, regex=True, na=False)
        if solo_operando:
            m &= uo["ESTADO"].eq("ACTIVA OPERANDO")
        return uo[m]
    return f


def _colegios(oficial: bool) -> Filtro:
    def f(c: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
        c = c[c["MUNICIPIO"].str.upper().str.contains("BOGOT", na=False)]
        es_oficial = c["SECTOR"].str.upper() == "OFICIAL"
        return c[es_oficial if oficial else ~es_oficial]
    return f


def _ips(patron: str) -> Filtro:
    return lambda c: c[c["naturaleza"].str.contains(patron, na=False)]


_UO = DIR_DESTINOS / "UO_DIRECTORIO_31082026.shp"
CATALOGO: dict[str, Capa] = {
    "vias": Capa(DIR_DESTINOS / "Vias principales.shp"),
    "corazones": Capa(DIR_DESTINOS / "CorazonProductivo.shp"),
    "abrazar": Capa(_UO, _uo("ABRAZAR")),
    "amar": Capa(_UO, _uo("CENTRO AMAR")),
    "atrapasuenos": Capa(_UO, _uo("ATRAPASUE", True)),
    "jardines": Capa(_UO, _uo("JARDIN", True)),
    "transitorio": Capa(_UO, _uo("TRANSITORIO")),
    "crecer": Capa(_UO, _uo("CRECER")),
    "integrarte": Capa(_UO, _uo("INTEGRARTE")),
    "cadis": Capa(DIR_DESTINOS / "centro-de-atencion-distrital-para-la-inclusion-social-cadis.gpkg"),
    "juventud": Capa(_UO, _uo("JUVENTUD")),
    "proteger": Capa(_UO, _uo("PROTEGER")),
    "comisarias": Capa(_UO, _uo("COMISARIAS")),
    "lavanderias": Capa(_UO, _uo("LAVANDERIA")),
    "comedores": Capa(_UO, _uo("COMEDORES")),
    "cdc": Capa(_UO, _uo("CDC", True)),
    "centro_dia": Capa(_UO, _uo("CENTRO DIA", True)),
    "lgbti": Capa(_UO, _uo("LGBTI")),
    "arte_cuidarte": Capa(_UO, _uo("ARTE DE CUIDAR")),
    "colegios_pub": Capa(DIR_DESTINOS / "COLEGIOS.gpkg", _colegios(True)),
    "colegios_priv": Capa(DIR_DESTINOS / "COLEGIOS.gpkg", _colegios(False)),
    "ips_pub": Capa(DIR_DESTINOS / "ips.gpkg", _ips("blica")),
    "ips_priv": Capa(DIR_DESTINOS / "ips.gpkg", _ips("Privada")),
    "cade": Capa(DIR_DESTINOS / "redcade.gpkg"),
    "justicia": Capa(DIR_DESTINOS / "CASAS DE JUSTICIA.gpkg"),
    "cultura": Capa(DIR_DESTINOS / "casacultura.gpkg"),
}


def _leer(ruta: Path) -> gpd.GeoDataFrame:
    if not ruta.exists():
        raise ErrorInsumo(f"no existe la capa {ruta}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            g = gpd.read_file(ruta)
        except Exception as exc:  # noqa: BLE001
            raise ErrorInsumo(f"no se pudo leer {ruta.name}: {exc}") from exc
    if g.crs is None:
        raise ErrorInsumo(f"{ruta.name} no tiene sistema de referencia declarado")
    return g


def _reparar_geometrias(g: gpd.GeoDataFrame, ambito: str, bitacora: Bitacora | None) -> gpd.GeoDataFrame:
    invalidas = ~g.geometry.is_valid
    n = int(invalidas.sum())
    if n:
        g = g.copy()
        g.loc[invalidas, "geometry"] = g.geometry[invalidas].make_valid()
        log.warning("%s: %d geometrías inválidas reparadas con make_valid", ambito, n)
    if bitacora is not None:
        bitacora.registrar("geometrías válidas", ambito, n == 0, f"{n} geometrías inválidas reparadas",
                           severidad="aviso")
    return g


@cronometrado
def sectores(p: Parametros, bitacora: Bitacora | None = None) -> gpd.GeoDataFrame:
    s = _leer(p.ruta_sectores).to_crs(p.crs)
    cods = [c for c in s.columns if c.upper() == "SCACODIGO"]
    if not cods:
        raise ErrorInsumo(f"{p.ruta_sectores.name} no trae la columna SCACODIGO")
    s = _reparar_geometrias(s, "sectores", bitacora)
    pts = s.geometry.centroid
    fuera = ~s.geometry.contains(pts)
    if p.origen == "interior":
        pts = pts.where(~fuera, s.geometry.representative_point())
    try:
        cod = s[cods[0]].astype("int64")
    except (TypeError, ValueError) as exc:
        raise ErrorInsumo(f"{p.ruta_sectores.name}: SCACODIGO tiene valores vacíos o no numéricos") from exc
    out = gpd.GeoDataFrame({"cod_sca": cod}, geometry=pts, crs=p.crs)
    log.info("sectores %s: %d polígonos; %d con el centroide afuera (origen=%s)",
             p.version_sca, len(out), int(fuera.sum()), p.origen)
    if bitacora is not None:
        controles.llave_unica(bitacora, pl.from_pandas(out[["cod_sca"]]), "sectores")
        bitacora.registrar("origen dentro del sector", "sectores",
                           p.origen == "centroide" or bool(s.geometry.buffer(1e-6).contains(out.geometry).all()),
                           f"{int(fuera.sum())} orígenes reubicados dentro del polígono")
    return out


def origen_fuera(p: Parametros) -> list[int]:
    s = sectores(dataclasses.replace(p, origen="centroide"))
    i = sectores(dataclasses.replace(p, origen="interior"))
    return s.loc[~s.geometry.geom_equals(i.geometry), "cod_sca"].astype(int).tolist()


@cronometrado
def capas(p: Parametros, bitacora: Bitacora | None = None,
          claves: list[str] | None = None) -> dict[str, gpd.GeoDataFrame]:
    leidas: dict[Path, gpd.GeoDataFrame] = {}
    out: dict[str, gpd.GeoDataFrame] = {}
    for clave in claves or list(CATALOGO):
        capa = CATALOGO[clave]
        if capa.archivo not in leidas:
            leidas[capa.archivo] = _leer(capa.archivo)
        g = leidas[capa.archivo]
        if capa.filtro is not None:
            try:
                g = capa.filtro(g)
            except (KeyError, AttributeError) as exc:
                raise ErrorInsumo(f"capa {clave}: {capa.archivo.name} no trae la columna que usa su filtro "
                                  f"({exc})") from exc
        g = g.to_crs(p.crs)
        vacias = int((g.geometry.isna() | g.geometry.is_empty).sum())
        g = g[g.geometry.notna() & ~g.geometry.is_empty][["geometry"]].reset_index(drop=True)
        g = _reparar_geometrias(g, f"capa.{clave}", bitacora)
        log.info("capa %-14s %5d elementos (%d vacíos descartados)", clave, len(g), vacias)
        if bitacora is not None:
            bitacora.registrar("capa con elementos", f"capa.{clave}", len(g) > 0, f"{len(g)} elementos")
        out[clave] = g
    return out
