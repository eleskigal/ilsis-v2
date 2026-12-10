import dataclasses
import logging
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
warnings.simplefilter("ignore")

import geopandas as gpd  # noqa: E402
import numpy as np  # noqa: E402
import polars as pl  # noqa: E402
from shapely.geometry import LineString, Point, Polygon  # noqa: E402

from ilsis_v2 import calculo, controles, flujo, geo, red  # noqa: E402
from ilsis_v2 import __main__ as cli  # noqa: E402
from ilsis_v2.config import ETAPAS, PONDERACIONES, Componente, Parametros, Ponderacion  # noqa: E402
from ilsis_v2.controles import Bitacora  # noqa: E402
from ilsis_v2.errores import ErrorConfiguracion, ErrorControl, ErrorInsumo  # noqa: E402

REF = RAIZ / "pruebas" / "referencia"
P = Parametros(usar_cache=True)
P_SIN_CACHE = Parametros(usar_cache=False)
CRS = P.crs


class Configuracion(unittest.TestCase):
    def test_parametros_invalidos(self):
        for malo in ({"origen": "esquina"}, {"tolerancia_t_m": -1}, {"metodo_percentil": "inventado"},
                     {"decimales_nodo": -1}):
            with self.assertRaises(ErrorConfiguracion):
                Parametros(**malo)

    def test_rutas_como_texto(self):
        self.assertIsInstance(Parametros(ruta_malla="x.shp").ruta_malla, Path)

    def test_pesos_heredados(self):
        b = Bitacora()
        for k, e in ETAPAS.items():
            controles.ponderacion(b, e, PONDERACIONES[k])
        self.assertEqual([r.ambito for r in b.avisos], ["integracion.equidad"])

    def test_peso_mal_escrito_bloquea(self):
        mala = Ponderacion((Componente("ilsis", (("n_vias", 0.7),)),))
        with self.assertRaises(ErrorControl):
            controles.ponderacion(Bitacora(), ETAPAS["inmediatez"], mala)


class Normalizacion(unittest.TestCase):
    EST = {"MIN": 0.0, "MAX": 1000.0, "P50": 100.0, "P75": 200.0, "P90": 500.0}

    def _n(self, norma, x):
        return pl.DataFrame({"x": x}).select(calculo.expr_norma("x", norma, self.EST)).to_series().to_list()

    def test_inversa_con_tope(self):
        self.assertEqual(self._n("inv_p90", [0.0, 250.0, 500.0, 900.0]), [1.0, 0.5, 0.0, 0.0])

    def test_inversa_minmax(self):
        self.assertEqual(self._n("inv_max", [0.0, 500.0, 1000.0]), [1.0, 0.5, 0.0])

    def test_directa_con_tope(self):
        self.assertEqual(self._n("dir_p50", [0.0, 50.0, 100.0, 300.0]), [0.0, 0.5, 1.0, 1.0])

    def test_percentil_tipo_stata(self):
        s = pl.Series("x", [1.0, 2.0, 3.0, 4.0])
        self.assertEqual(calculo.percentil(s, 50, "averaged_inverted_cdf", 7), 2.5)


class Deciles(unittest.TestCase):
    def test_universo_real(self):
        df = calculo.ordenar(pl.DataFrame({"ilsis": np.linspace(1, 0, 1109)}))
        self.assertEqual(df["orden"].to_list(), list(range(1, 1110)))
        self.assertEqual(int((df["decil"] == 1).sum()), 110)
        controles.orden_y_deciles(Bitacora(), df, "sintético")

    def test_tamanos_de_universo(self):
        for n in range(10, 2001):
            d = calculo.ordenar(pl.DataFrame({"ilsis": np.arange(n, dtype=float)}))
            tam = d.group_by("decil").len()["len"]
            self.assertEqual(sorted(d["decil"].unique().to_list()), list(range(1, 11)), n)
            self.assertLessEqual(tam.max() - tam.min(), 1, n)

    def test_nulos_y_nan_sin_puesto(self):
        d = calculo.ordenar(pl.DataFrame({"ilsis": [0.9, None, 0.1, float("nan")]}))
        self.assertEqual(d["orden"].to_list(), [1, None, 2, None])
        self.assertEqual(d["decil"].to_list(), [5, None, 10, None])


class Controles(unittest.TestCase):
    def test_rango_con_nan_bloquea(self):
        with self.assertRaises(ErrorControl):
            controles.rango_unitario(Bitacora(), pl.DataFrame({"x": [0.5, float("nan")]}), ["x"], "prueba")

    def test_avisos_y_fallidos_separados(self):
        b = Bitacora()
        b.registrar("a", "x", False, "aviso", severidad="aviso")
        with self.assertRaises(ErrorControl):
            b.registrar("b", "y", False, "grave")
        self.assertEqual([r.ambito for r in b.avisos], ["x"])
        self.assertEqual([r.ambito for r in b.fallidos], ["y"])
        b.incorporar([{"control": "c", "ambito": "z", "superado": True, "severidad": "bloqueante", "detalle": ""}],
                     " (caché)")
        self.assertEqual(b.resultados[-1].ambito, "z (caché)")

    def test_llave_repetida(self):
        with self.assertRaises(ErrorControl):
            controles.llave_unica(Bitacora(), pl.DataFrame({"cod_sca": [1, 2, 2]}), "prueba")

    def test_distancia_infinita(self):
        with self.assertRaises(ErrorControl):
            controles.distancias_validas(Bitacora(), pl.DataFrame({"a": [1.0, np.inf]}), ["a"], "prueba")

    def test_nulos(self):
        with self.assertRaises(ErrorControl):
            controles.sin_nulos(Bitacora(), pl.DataFrame({"a": [1.0, None]}), ["a"], "prueba")

    def test_universo_incompleto(self):
        with self.assertRaises(ErrorControl):
            controles.universo_completo(Bitacora(), pl.DataFrame({"cod_sca": [1]}), "p", pl.Series([1, 2]))


CALLES = gpd.GeoDataFrame(geometry=[
    LineString([(0, 0), (100, 0)]),
    LineString([(0, 0), (0, 100), (100, 100), (100, 0)]),
    LineString([(100, 0), (200, 0)]),
    LineString([(200, 0), (300, 0)]),
    LineString([(1000, 1000), (1010, 1000)]),
], crs=CRS)


class RedDePrueba(unittest.TestCase):
    def _punto(self, x, y):
        return gpd.GeoDataFrame(geometry=[Point(x, y)], crs=CRS)

    def test_paralelos_toman_el_minimo(self):
        R = red.construir_red(P, CALLES)
        self.assertEqual((R.n_paralelos, R.n_nodos), (1, 4))
        r = red.distancia_a_capa(R, self._punto(0, -10), self._punto(300, -5))
        self.assertAlmostEqual(r["d_red"].iloc[0], 315, places=3)

    def test_poligono_contiene_al_origen(self):
        R = red.construir_red(P, CALLES)
        poli = gpd.GeoDataFrame(geometry=[Polygon([(140, 0), (160, 0), (160, 10), (140, 10)])], crs=CRS)
        self.assertEqual(red.distancia_a_capa(R, self._punto(150, 5), poli)["d_red"].iloc[0], 0)

    def test_nunca_menor_que_recta(self):
        R = red.construir_red(P, CALLES)
        r = red.distancia_a_capa(R, self._punto(50, 50), self._punto(60, 50))
        self.assertGreaterEqual(r["d_red"].iloc[0], r["d_recta"].iloc[0])

    def test_cruce_local_si_avenida_no(self):
        calles = gpd.GeoDataFrame({"MVITIPO": ["CL", "KR"]}, geometry=[
            LineString([(0, 0), (200, 0)]), LineString([(100, -100), (100, 100)])], crs=CRS)
        self.assertEqual(red.construir_red(P, calles).reparacion["cruces_unidos"], 1)
        calles["MVITIPO"] = ["AK", "KR"]
        self.assertEqual(red.construir_red(P, calles).reparacion["cruces_unidos"], 0)


class ResultadosValidados(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = flujo.ejecutar(P_SIN_CACHE, escribir=False)

    def test_distancias_iguales(self):
        ref = pl.read_parquet(REF / "distancias_v2.parquet")
        j = ref.join(self.res.distancias, on="cod_sca", suffix="_nuevo")
        self.assertEqual(j.height, ref.height)
        for c in ref.columns[1:]:
            self.assertLess(float((j[c] - j[f"{c}_nuevo"]).abs().max()), 1e-6, c)

    def test_indice_igual(self):
        for k in ETAPAS:
            ref = pl.read_parquet(REF / f"ilsis_v2_{k}.parquet")
            j = ref.join(self.res.etapas[k], on="cod_sca", suffix="_nuevo")
            self.assertEqual(j.height, 1109, k)
            self.assertLess(float((j["ilsis"] - j["ilsis_nuevo"]).abs().max()), 1e-9, k)
            self.assertTrue((j["orden"] == j["orden_nuevo"]).all(), k)
            self.assertTrue((j["decil"] == j["decil_nuevo"]).all(), k)

    def test_solo_los_avisos_conocidos(self):
        self.assertEqual(sorted(r.ambito for r in self.res.bitacora.avisos), ["integracion.equidad", "sectores"])

    def test_cache_reproduce(self):
        flujo.ejecutar(P, escribir=False)
        con = flujo.ejecutar(P, escribir=False)
        self.assertTrue(con.distancias.equals(self.res.distancias))
        self.assertIn("distancias (caché)", {r.ambito for r in con.bitacora.resultados})
        self.assertEqual(len(con.bitacora.resultados), len(self.res.bitacora.resultados) + 2)
        for k in self.res.etapas:
            self.assertTrue(con.etapas[k].equals(self.res.etapas[k]), k)


class Errores(unittest.TestCase):
    def test_filtro_sin_columna(self):
        sin_col = gpd.GeoDataFrame({"otra": [1]}, geometry=[Point(0, 0)], crs=CRS)
        capa = dataclasses.replace(geo.CATALOGO["abrazar"])
        with mock.patch.object(geo, "_leer", return_value=sin_col), \
                mock.patch.dict(geo.CATALOGO, {"abrazar": capa}, clear=True):
            with self.assertRaises(ErrorInsumo):
                geo.capas(P, claves=["abrazar"])

    def test_malla_inexistente(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = dataclasses.replace(P_SIN_CACHE, ruta_malla=Path(tmp) / "no_existe.shp", dir_intermedios=Path(tmp))
            with self.assertRaises(ErrorInsumo):
                flujo.ejecutar(p, escribir=False)

    def test_poligono_invalido_se_repara(self):
        corbatin = Polygon([(0, 0), (10, 10), (10, 0), (0, 10)])
        b = Bitacora()
        r = geo._reparar_geometrias(gpd.GeoDataFrame(geometry=[corbatin], crs=CRS), "prueba", b)
        self.assertTrue(r.geometry.is_valid.all())
        self.assertEqual([x.ambito for x in b.avisos], ["prueba"])

    def test_consola_devuelve_error(self):
        with mock.patch.object(cli, "ejecutar", side_effect=ErrorInsumo("prueba")), \
                mock.patch.object(cli, "configurar_registro", return_value=logging.getLogger("x")):
            self.assertEqual(cli.main([]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
