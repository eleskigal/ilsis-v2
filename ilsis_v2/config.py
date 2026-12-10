from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .errores import ErrorConfiguracion

VERSION = "2.0.1"
RAIZ = Path(__file__).resolve().parents[1]
DIR_DATOS = RAIZ / "datos"
DIR_LIBROS = DIR_DATOS / "libros_ilsis"
DIR_DESTINOS = DIR_DATOS / "destinos"
N_SCA = 1109

NORMAS = {"inv_p90", "inv_p75", "inv_max", "dir_p50", "dir_p75", "dir_p90"}
LLAVE_HOJA = {
    "VIASPRINCIPALES": "B",
    "CORAZONESPRODUCTIVOS": "B",
    "DIVERSIDADSOCIOECONOMICA": "B",
    "ATENCIÓNDISTRITAL": "B",
    "POBLACIÓN VÍCTIMA": "B",
    "POBLACIÓN EN GRUPO AYB": "B",
}
Origen = Literal["centroide", "interior"]
Cruces = Literal["ninguno", "locales", "todos"]
METODOS_PERCENTIL = ("averaged_inverted_cdf", "linear", "inverted_cdf", "nearest", "midpoint", "lower", "higher",
                     "hazen", "weibull", "median_unbiased", "normal_unbiased", "closest_observation",
                     "interpolated_inverted_cdf")


@dataclass(frozen=True)
class Variable:
    clave: str
    etiqueta: str
    hoja: str
    columna: str
    norma: str
    grupo: str
    peso: float = 1.0

    def __post_init__(self) -> None:
        if self.norma not in NORMAS:
            raise ErrorConfiguracion(f"norma desconocida: {self.norma}")


@dataclass(frozen=True)
class Etapa:
    clave: str
    nombre: str
    archivo: str
    hoja_final: str
    variables: tuple[Variable, ...]
    divisor_servicios: int


_BASE = (
    Variable("vias", "Cercanía a vía principal", "VIASPRINCIPALES", "D", "inv_p90", "vias"),
    Variable("corazones", "Cercanía a corazones productivos", "CORAZONESPRODUCTIVOS", "D", "inv_p90", "corazones"),
    Variable("homicidios", "Homicidios", "PRINCIPAL", "H", "inv_p90", "seguridad"),
    Variable("hurto", "Hurto", "PRINCIPAL", "I", "inv_p90", "seguridad"),
    Variable("lesiones", "Lesiones personales", "PRINCIPAL", "J", "inv_p90", "seguridad"),
    Variable("rinas", "Riñas", "PRINCIPAL", "K", "inv_p75", "seguridad"),
    Variable("pandillas", "Pandillas", "PRINCIPAL", "L", "inv_p90", "seguridad"),
    Variable("narcoticos", "Narcóticos", "PRINCIPAL", "M", "inv_p90", "seguridad"),
    Variable("diversidad", "Índice de diversidad socioeconómica (IHH)", "DIVERSIDADSOCIOECONOMICA", "P", "inv_max",
             "diversidad"),
)


def _serv(clave: str, etiqueta: str, col: str, peso: float, norma: str = "inv_p90") -> Variable:
    return Variable(clave, etiqueta, "ATENCIÓNDISTRITAL", col, norma, "servicios", peso)


INMEDIATEZ = Etapa(
    clave="inmediatez",
    nombre="Inmediatez",
    archivo="ILSIS INMEDIATEZ.xlsx",
    hoja_final="VERSION 04052026",
    variables=_BASE + (
        _serv("abrazar", "Centro Abrazar", "D", 1),
        _serv("amar", "Centro Amar", "E", 1),
        _serv("atrapasuenos", "Atrapasueños", "F", 1),
        _serv("jardines", "Jardines infantiles", "G", 0.5),
        _serv("transitorio", "Cuidado transitorio día–noche", "H", 0.5, "inv_max"),
        _serv("colegios_pub", "Colegios públicos", "I", 1),
        _serv("colegios_priv", "Colegios privados", "J", 0.5, "inv_p75"),
        _serv("crecer", "Centro Crecer", "K", 0.5),
        _serv("integrarte", "Centro Integrarte", "L", 0.5),
        _serv("cadis", "CADIS", "M", 0.5),
        _serv("juventud", "Casa de juventud", "N", 0.5),
        _serv("proteger", "Centros Proteger", "O", 0.5, "inv_max"),
        _serv("ips_pub", "IPS públicas", "P", 1),
        _serv("comisarias", "Comisarías de familia", "Q", 0.5),
        _serv("lavanderias", "Lavanderías", "R", 0.5),
        _serv("comedores", "Comedores", "S", 0.5),
        _serv("cdc", "CDC", "T", 0.5),
        _serv("cade", "SuperCADE", "U", 1),
    ),
    divisor_servicios=18,
)

EMERGENCIA = Etapa(
    clave="emergencia",
    nombre="Emergencia",
    archivo="ILSIS EMERGENCIA.xlsx",
    hoja_final="VERSION 04052026",
    variables=_BASE + (
        _serv("abrazar", "Centro Abrazar", "D", 0.5),
        _serv("amar", "Centro Amar", "E", 1),
        _serv("atrapasuenos", "Atrapasueños", "F", 0.5),
        _serv("jardines", "Jardines infantiles", "G", 1),
        _serv("transitorio", "Cuidado transitorio día–noche", "H", 1, "inv_max"),
        _serv("centro_dia", "Centro Día", "V", 0.5),
        _serv("colegios_pub", "Colegios públicos", "I", 1),
        _serv("colegios_priv", "Colegios privados", "J", 0.5, "inv_p75"),
        _serv("crecer", "Centro Crecer", "K", 1),
        _serv("lgbti", "Casas LGBTI", "W", 0.5),
        _serv("integrarte", "Centro Integrarte", "L", 1),
        _serv("cadis", "CADIS", "M", 1),
        _serv("juventud", "Casa de juventud", "N", 0.5),
        _serv("proteger", "Centros Proteger", "O", 1, "inv_max"),
        _serv("ips_pub", "IPS públicas", "P", 1),
        _serv("ips_priv", "IPS privadas", "X", 0.5, "inv_p75"),
        _serv("comisarias", "Comisarías de familia", "Q", 1),
        _serv("lavanderias", "Lavanderías", "R", 0.5),
        _serv("comedores", "Comedores", "S", 1),
        _serv("cdc", "CDC", "T", 0.5),
        _serv("justicia", "Casas de justicia", "Y", 1),
        _serv("cultura", "Casas de cultura", "Z", 0.5),
        _serv("cade", "SuperCADE", "U", 1),
    ),
    divisor_servicios=23,
)

INTEGRACION = Etapa(
    clave="integracion",
    nombre="Integración local",
    archivo="ILSIS INTEGRACIÓN LOCAL.1.xlsx",
    hoja_final="Hoja1",
    variables=_BASE + (
        _serv("atrapasuenos", "Atrapasueños", "D", 0.5),
        _serv("jardines", "Jardines infantiles", "E", 1),
        _serv("arte_cuidarte", "Arte de cuidarte", "T", 1),
        _serv("transitorio", "Cuidado transitorio día–noche", "F", 1, "inv_max"),
        _serv("centro_dia", "Centro Día", "U", 1),
        _serv("colegios_pub", "Colegios públicos", "G", 1),
        _serv("colegios_priv", "Colegios privados", "H", 0.5, "inv_p75"),
        _serv("lgbti", "Casas LGBTI", "V", 1),
        _serv("crecer", "Centro Crecer", "I", 1),
        _serv("integrarte", "Centro Integrarte", "J", 1),
        _serv("cadis", "CADIS", "K", 1),
        _serv("juventud", "Casa de juventud", "L", 1),
        _serv("proteger", "Centros Proteger", "M", 1, "inv_max"),
        _serv("ips_pub", "IPS públicas", "N", 1),
        _serv("ips_priv", "IPS privadas", "W", 1, "inv_p75"),
        _serv("justicia", "Casas de justicia", "X", 1),
        _serv("comisarias", "Comisarías de familia", "O", 0.5),
        _serv("cdc", "CDC", "R", 1),
        _serv("comedores", "Comedores", "Y", 0.5, "inv_p75"),
        _serv("cultura", "Casas de cultura", "Z", 1),
        _serv("cade", "SuperCADE", "S", 0.5),
        Variable("victimas", "Concentración de población víctima", "POBLACIÓN VÍCTIMA", "D", "dir_p50", "equidad",
                 0.1667),
        Variable("sisben_ab", "Población en grupos A y B del Sisbén", "POBLACIÓN EN GRUPO AYB", "H", "dir_p75",
                 "equidad", 0.1667),
        Variable("ssv", "Población que no supera derechos de SSV", "PRINCIPAL", "AL", "dir_p90", "equidad", 0.1667),
    ),
    divisor_servicios=21,
)

ETAPAS: dict[str, Etapa] = {e.clave: e for e in (INMEDIATEZ, EMERGENCIA, INTEGRACION)}


@dataclass(frozen=True)
class Componente:
    nombre: str
    terminos: tuple[tuple[str, float], ...]
    divisor: float = 1.0

    def suma_pesos(self) -> float:
        return sum(w for _, w in self.terminos) / self.divisor


@dataclass(frozen=True)
class Ponderacion:
    componentes: tuple[Componente, ...]

    def __getitem__(self, nombre: str) -> Componente:
        for c in self.componentes:
            if c.nombre == nombre:
                return c
        raise KeyError(nombre)


def _seguridad(etapa: Etapa) -> Componente:
    seg = [v.clave for v in etapa.variables if v.grupo == "seguridad"]
    return Componente("seguridad", tuple((f"n_{c}", 1.0) for c in seg), divisor=len(seg))


def _servicios(etapa: Etapa) -> Componente:
    serv = [v for v in etapa.variables if v.grupo == "servicios"]
    if len(serv) != etapa.divisor_servicios:
        raise ErrorConfiguracion(f"{etapa.clave}: {len(serv)} servicios y divisor {etapa.divisor_servicios}")
    return Componente("servicios", tuple((f"n_{v.clave}", v.peso) for v in serv), divisor=etapa.divisor_servicios)


def _ponderacion(etapa: Etapa) -> Ponderacion:
    if etapa.clave in ("inmediatez", "emergencia"):
        return Ponderacion((
            _seguridad(etapa),
            _servicios(etapa),
            Componente("eficiencia", (("n_vias", 0.1), ("n_corazones", 0.2), ("n_diversidad", 0.1)), 0.4),
            Componente("equidad", (("servicios", 1.0),)),
            Componente("ilsis", (("eficiencia", 0.4), ("equidad", 0.4), ("seguridad", 0.2))),
        ))
    equidad = tuple((f"n_{v.clave}", v.peso) for v in etapa.variables if v.grupo == "equidad")
    return Ponderacion((
        _seguridad(etapa),
        _servicios(etapa),
        Componente("eficiencia", (("n_vias", 0.075), ("n_corazones", 0.075), ("seguridad", 0.075),
                                  ("n_diversidad", 0.075), ("servicios", 0.2)), 0.5),
        Componente("equidad", equidad, 0.5),
        Componente("ilsis", (("eficiencia", 1.0), ("equidad", 1.0)), 2.0),
    ))


PONDERACIONES: dict[str, Ponderacion] = {k: _ponderacion(e) for k, e in ETAPAS.items()}


@dataclass(frozen=True)
class Parametros:
    version_sca: str = "v1222"
    ruta_sectores: Path = DIR_DATOS / "sectores" / "SECTOR.shp"
    origen: Origen = "interior"
    crs: str = "EPSG:3116"
    ruta_malla: Path = DIR_DATOS / "malla" / "Malla_Vial_Integral_Bogota_D_C.shp"
    reparar_malla: bool = True
    cruces: Cruces = "locales"
    tolerancia_t_m: float = 2.0
    tolerancia_nodo_m: float = 1.0
    tolerancia_destino_m: float = 20.0
    decimales_nodo: int = 2
    k_salidas: int = 8
    margen_salida_m: float = 50.0
    metodo_percentil: str = "averaged_inverted_cdf"
    cifras_percentil: int = 7
    dir_intermedios: Path = RAIZ / "intermedios"
    dir_salidas: Path = RAIZ / "resultados"
    usar_cache: bool = True

    def __post_init__(self) -> None:
        for f in dataclasses.fields(self):
            if f.type in ("Path", Path) and not isinstance(getattr(self, f.name), Path):
                object.__setattr__(self, f.name, Path(getattr(self, f.name)))
        if self.origen not in ("centroide", "interior"):
            raise ErrorConfiguracion(f"origen inválido: {self.origen}")
        if self.cruces not in ("ninguno", "locales", "todos"):
            raise ErrorConfiguracion(f"cruces inválido: {self.cruces}")
        for nombre in ("tolerancia_t_m", "tolerancia_nodo_m", "tolerancia_destino_m", "margen_salida_m"):
            if getattr(self, nombre) < 0:
                raise ErrorConfiguracion(f"{nombre} no puede ser negativo")
        if self.k_salidas < 1:
            raise ErrorConfiguracion("k_salidas debe ser al menos 1")
        if not 0 <= self.decimales_nodo <= 6:
            raise ErrorConfiguracion("decimales_nodo debe estar entre 0 y 6")
        if self.cifras_percentil < 1:
            raise ErrorConfiguracion("cifras_percentil debe ser al menos 1")
        if self.metodo_percentil not in METODOS_PERCENTIL:
            raise ErrorConfiguracion(f"metodo_percentil inválido: {self.metodo_percentil}")

    def como_dict(self) -> dict:
        out = {}
        for f in dataclasses.fields(self):
            v = getattr(self, f.name)
            if isinstance(v, Path):
                v = relativa(v)
            out[f.name] = v
        return out

    def parametros_red(self) -> dict:
        claves = ("version_sca", "ruta_sectores", "origen", "crs", "ruta_malla", "reparar_malla", "cruces",
                  "tolerancia_t_m", "tolerancia_nodo_m", "tolerancia_destino_m", "decimales_nodo", "k_salidas",
                  "margen_salida_m")
        d = self.como_dict()
        return {k: d[k] for k in claves}


def relativa(ruta: Path) -> str:
    try:
        return ruta.resolve().relative_to(RAIZ).as_posix()
    except ValueError:
        return ruta.as_posix()
