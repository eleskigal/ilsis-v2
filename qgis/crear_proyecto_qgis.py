import json
import os
import sys
from pathlib import Path

from qgis.core import (Qgis, QgsApplication, QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsLayoutExporter,
                       QgsLayoutItemLabel, QgsLayoutItemLegend, QgsLayoutItemMap, QgsLayoutItemPicture,
                       QgsLayoutItemScaleBar, QgsLayoutItemShape, QgsLayoutPoint, QgsLayoutSize, QgsLegendStyle,
                       QgsPalLayerSettings, QgsPrintLayout, QgsProject, QgsRendererCategory, QgsTextBufferSettings,
                       QgsTextFormat, QgsUnitTypes, QgsVectorLayer, QgsVectorLayerSimpleLabeling)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont

PREFIJO = os.environ.get("QGIS_PREFIX_PATH", r"C:\Program Files\QGIS 3.38.1\apps\qgis")
QgsApplication.setPrefixPath(PREFIJO, True)
app = QgsApplication([], False)
app.initQgis()

RAIZ = Path(__file__).resolve().parents[1]
DIR_MAPAS = RAIZ / "resultados" / "mapas"
GPKG = DIR_MAPAS / "ilsis_v2_mapas.gpkg"
LAMINAS = DIR_MAPAS / "laminas"
PROYECTO = Path(__file__).resolve().parent / "ILSIS_V2.qgz"
if not GPKG.exists():
    sys.exit(f"Falta {GPKG}: corra primero python correr_ilsis.py")
LAMINAS.mkdir(parents=True, exist_ok=True)

ESTILO = json.loads((DIR_MAPAS / "estilo_mapas.json").read_text(encoding="utf-8"))
COL = ESTILO["colores"]
INK, TEXT2, LABEL, RULE, PAPER = COL["ink"], COL["text2"], COL["label"], COL["rule"], COL["paper"]
ROJO, AMARILLO, GRIS_TINTE = COL["rojo"], COL["amarillo"], COL["gris_tinte"]
DECILES = ESTILO["deciles"]
CIFRAS = ESTILO["cifras"]
FUENTE = ("Fuente: elaboración propia con los libros ILSIS de la Consejería de Paz, Víctimas y Reconciliación, "
          "la malla vial integral de Bogotá (2024) y los sectores catastrales v12.22 (UAECD), 2026 (dato preliminar).")
VERSIONES = [("v1", "ILSIS V1", "Línea recta, el índice publicado"),
             ("intermedio", "Paso intermedio", "Caminando desde el centroide"),
             ("v2", "ILSIS V2", "Caminando desde un punto del sector")]
SUBTITULOS = {
    "inmediatez": ("Vías, corazones productivos y diversidad", "Cercanía a los servicios sociales",
                   "Eficiencia y equidad pesan el 80% del puntaje; la seguridad, el 20%"),
    "integracion": ("Vías, corazones, seguridad, diversidad y servicios", "Víctimas, Sisbén A y B y SSV",
                    "Eficiencia y equidad pesan lo mismo en el puntaje final"),
}
SUBTITULOS["emergencia"] = SUBTITULOS["inmediatez"]
W, H, M = 338.67, 190.5, 12.0
MM = QgsUnitTypes.LayoutMillimeters

proyecto = QgsProject.instance()
proyecto.clear()
proyecto.setCrs(proyecto.crs().fromEpsgId(3116))
proyecto.writeEntryBool("Paths", "/Absolute", False)


def relleno(color, borde=PAPER, ancho=0.05, vacio=False):
    return QgsFillSymbol.createSimple({"color": color, "outline_color": borde, "outline_width": str(ancho),
                                       "outline_width_unit": "MM", "style": "no" if vacio else "solid"})


def capa_sectores(nombre):
    lyr = QgsVectorLayer(f"{GPKG}|layername=sectores", nombre, "ogr")
    if not lyr.isValid():
        sys.exit(f"No se pudo abrir {GPKG}")
    return lyr


def capa_deciles(campo, nombre):
    lyr = capa_sectores(nombre)
    cats = [QgsRendererCategory(d, relleno(DECILES[d - 1]), f"Decil {d}" + (" (mejor)" if d == 1 else ""))
            for d in range(1, 11)]
    cats.append(QgsRendererCategory(None, relleno(PAPER, RULE, 0.1), "Fuera del universo"))
    lyr.setRenderer(QgsCategorizedSymbolRenderer(campo, cats))
    proyecto.addMapLayer(lyr, False)
    return lyr


def capa_cambio(etapa, nombre):
    lyr = capa_sectores(nombre)
    clases = [("Sube", ROJO, "Sube de decil en el V2"), ("Baja", AMARILLO, "Baja de decil en el V2"),
              ("Mismo decil", GRIS_TINTE, "Mismo decil")]
    cats = [QgsRendererCategory(v, relleno(c), et) for v, c, et in clases]
    cats.append(QgsRendererCategory(None, relleno(PAPER, RULE, 0.1, vacio=True), "Fuera del universo"))
    lyr.setRenderer(QgsCategorizedSymbolRenderer(f"{etapa}_cambio", cats))
    proyecto.addMapLayer(lyr, False)
    return lyr


def formato(familia, tam, color):
    tf = QgsTextFormat()
    tf.setFont(QFont(familia))
    tf.setSize(tam)
    tf.setColor(QColor(color))
    return tf


def capa_localidades(etiquetas):
    lyr = QgsVectorLayer(f"{GPKG}|layername=localidades", "Localidades" + (" (etiquetas)" if etiquetas else ""), "ogr")
    lyr.renderer().setSymbol(relleno(PAPER, TEXT2, 0.25, vacio=True))
    if etiquetas:
        p = QgsPalLayerSettings()
        p.fieldName = 'upper("localidad")'
        p.isExpression = True
        tf = formato("Oswald", 5.5, INK)
        buf = QgsTextBufferSettings()
        buf.setEnabled(True)
        buf.setSize(0.6)
        buf.setColor(QColor(PAPER))
        tf.setBuffer(buf)
        p.setFormat(tf)
        p.placement = Qgis.LabelPlacement.OverPoint
        lyr.setLabeling(QgsVectorLayerSimpleLabeling(p))
        lyr.setLabelsEnabled(True)
    proyecto.addMapLayer(lyr, False)
    return lyr


universo = capa_sectores("tmp")
universo.setSubsetString("universo = 1")
EXT = universo.extent()
EXT.grow(600)
del universo


def etiqueta(lay, texto, x, y, w, h, familia, tam, color=INK, mayus=False, espaciado=0.0):
    lab = QgsLayoutItemLabel(lay)
    lab.setText(texto.upper() if mayus else texto)
    tf = formato(familia, tam, color)
    if espaciado:
        f = tf.font()
        f.setLetterSpacing(QFont.AbsoluteSpacing, espaciado)
        tf.setFont(f)
    lab.setTextFormat(tf)
    lab.setHAlign(Qt.AlignLeft)
    lab.setVAlign(Qt.AlignTop)
    lab.setMarginX(0)
    lab.setMarginY(0)
    lay.addLayoutItem(lab)
    lab.attemptMove(QgsLayoutPoint(x, y, MM))
    lab.attemptResize(QgsLayoutSize(w, h, MM))


def mapa(lay, capas, x, y, w, h):
    m = QgsLayoutItemMap(lay)
    m.setRect(0, 0, w, h)
    lay.addLayoutItem(m)
    m.attemptMove(QgsLayoutPoint(x, y, MM))
    m.attemptResize(QgsLayoutSize(w, h, MM))
    m.setLayers(capas)
    m.setKeepLayerSet(True)
    m.setCrs(proyecto.crs())
    m.zoomToExtent(EXT)
    m.setFrameEnabled(False)
    m.setBackgroundColor(QColor(PAPER))
    return m


def norte_y_escala(lay, m, x, y):
    n = QgsLayoutItemPicture(lay)
    n.setPicturePath(str(Path(PREFIJO) / "svg" / "arrows" / "NorthArrow_02.svg"))
    n.setSvgFillColor(QColor(INK))
    n.setSvgStrokeColor(QColor(INK))
    lay.addLayoutItem(n)
    n.attemptMove(QgsLayoutPoint(x, y, MM))
    n.attemptResize(QgsLayoutSize(7, 9, MM))
    e = QgsLayoutItemScaleBar(lay)
    e.setLinkedMap(m)
    e.setStyle("Line Ticks Up")
    e.setUnits(QgsUnitTypes.DistanceKilometers)
    e.setUnitLabel("km")
    e.setUnitsPerSegment(2.5)
    e.setNumberOfSegments(2)
    e.setNumberOfSegmentsLeft(0)
    e.setLineColor(QColor(INK))
    e.setLineWidth(0.3)
    e.setTextFormat(formato("Oswald", 7, LABEL))
    lay.addLayoutItem(e)
    e.attemptMove(QgsLayoutPoint(x + 10, y + 2, MM))


def leyenda(lay, m, capa, x, y, titulo):
    lg = QgsLayoutItemLegend(lay)
    lg.setLinkedMap(m)
    lg.setAutoUpdateModel(False)
    raiz = lg.model().rootGroup()
    raiz.removeAllChildren()
    raiz.addLayer(capa)
    nodo = raiz.findLayer(capa.id())
    nodo.setCustomProperty("legend/title-style", "hidden")
    nodo.setUseLayerName(False)
    nodo.setName("")
    lg.setTitle(titulo)
    for estilo, familia, tam, color in [(QgsLegendStyle.Title, "Oswald Medium", 8, LABEL),
                                        (QgsLegendStyle.SymbolLabel, "Montserrat", 7.5, INK),
                                        (QgsLegendStyle.Subgroup, "Oswald", 7, LABEL)]:
        lg.rstyle(estilo).setTextFormat(formato(familia, tam, color))
    lg.setSymbolWidth(6)
    lg.setSymbolHeight(4)
    lg.setBackgroundEnabled(False)
    lg.setFrameEnabled(False)
    lay.addLayoutItem(lg)
    lg.attemptMove(QgsLayoutPoint(x, y, MM))
    lg.refresh()


def regla(lay, x, y, w, color=RULE, grosor=0.3):
    s = QgsLayoutItemShape(lay)
    s.setShapeType(QgsLayoutItemShape.Rectangle)
    s.setSymbol(QgsFillSymbol.createSimple({"color": color, "outline_style": "no"}))
    lay.addLayoutItem(s)
    s.attemptMove(QgsLayoutPoint(x, y, MM))
    s.attemptResize(QgsLayoutSize(w, grosor, MM))


def nueva_lamina(nombre, antetitulo, titulo, bajada):
    lay = QgsPrintLayout(proyecto)
    lay.initializeDefaults()
    lay.setName(nombre)
    lay.pageCollection().page(0).setPageSize(QgsLayoutSize(W, H, MM))
    proyecto.layoutManager().addLayout(lay)
    etiqueta(lay, antetitulo, M, 9, 250, 5, "Oswald", 8.5, LABEL, mayus=True, espaciado=1.2)
    etiqueta(lay, titulo, M, 15, 310, 12, "Montserrat ExtraBold", 19)
    etiqueta(lay, bajada, M, 28, 310, 6, "Playfair Display", 10, TEXT2)
    regla(lay, M, H - 13, W - 2 * M)
    etiqueta(lay, FUENTE, M, H - 11, W - 2 * M, 6, "Montserrat", 6.5, LABEL)
    return lay


def tres_mapas(lay, capas, titulos, grupo, titulo_leyenda):
    hm, wm, y0 = 122, 66, 40
    for i, (campo, nombre, sub) in enumerate(titulos):
        x = M + i * (wm + 8)
        capa = capa_deciles(campo, f"{grupo.name()} · {nombre}")
        grupo.addLayer(capa)
        m = mapa(lay, [capas, capa], x, y0 + 8, wm, hm)
        etiqueta(lay, f"{i + 1}. {nombre}", x, y0, wm, 4, "Oswald Medium", 9, INK, mayus=True, espaciado=0.8)
        etiqueta(lay, sub, x, y0 + 4, wm, 4, "Montserrat", 7, LABEL)
    xl = M + 3 * (wm + 8) + 2
    leyenda(lay, m, capa, xl, y0 + 8, titulo_leyenda)
    norte_y_escala(lay, m, xl, y0 + 8 + hm - 22)


def exportar(lay, base):
    ex = QgsLayoutExporter(lay)
    img = QgsLayoutExporter.ImageExportSettings()
    img.dpi = 1920 / (W / 25.4)
    pdf = QgsLayoutExporter.PdfExportSettings()
    pdf.rasterizeWholeImage = False
    if ex.exportToImage(str(LAMINAS / f"{base}.png"), img) != QgsLayoutExporter.Success or \
            ex.exportToPdf(str(LAMINAS / f"{base}.pdf"), pdf) != QgsLayoutExporter.Success:
        sys.exit(f"No se pudo exportar la lámina {base}")


arbol = proyecto.layerTreeRoot()
loc_sin, loc_con = capa_localidades(False), capa_localidades(True)
arbol.addLayer(loc_sin)
arbol.addLayer(loc_con)

for n, (k, c) in enumerate(CIFRAS.items(), start=1):
    nombre = c["nombre"]
    grupo = arbol.addGroup(nombre)

    lay = nueva_lamina(f"{n}A · {nombre} · V1, paso intermedio y V2", f"ILSIS · {nombre} · {c['n']} sectores catastrales",
                       f"Medir caminando mueve de decil al {c['pct_cambian']} de los sectores",
                       "Decil del índice por sector catastral en cada versión. El decil uno, en rojo, agrupa los "
                       "sectores con mejor puntaje: los más aptos para la localización.")
    tres_mapas(lay, loc_sin, [(f"{k}_decil_{v}", t, s) for v, t, s in VERSIONES], grupo, "Decil del ILSIS")
    exportar(lay, f"{n}A_{k}_versiones")

    lay = nueva_lamina(f"{n}B · {nombre} · cambio del V1 al V2", f"ILSIS · {nombre} · ILSIS V1 frente al ILSIS V2",
                       f"{c['cambian']} de {c['n']} sectores cambian de decil al medir caminando",
                       "Comparación del decil de cada sector catastral entre el índice publicado, medido en línea "
                       "recta, y el ILSIS V2, medido a pie por la malla vial.")
    capa = capa_cambio(k, f"{nombre} · cambio V1 → V2")
    grupo.addLayer(capa)
    hm, wm, y0 = 128, 70, 40
    m = mapa(lay, [loc_con, capa], M, y0, wm, hm)
    leyenda(lay, m, capa, M + wm + 6, y0, "ILSIS V1 → ILSIS V2")
    norte_y_escala(lay, m, M + wm + 6, y0 + hm - 22)
    xc, yc = 175, y0 + 2
    bloques = [(c["pct_cambian"], "de los sectores del universo cambia de decil"),
               (f"{c['suben']} · {c['bajan']}", "suben · bajan de decil en el ILSIS V2"),
               (c["decil1_comun"], f"de los {c['decil1_v2']} sectores del decil 1 del V2 ya estaban en el decil 1 del V1")]
    for j, (cifra, texto) in enumerate(bloques):
        yy = yc + j * 38
        regla(lay, xc, yy, 140)
        etiqueta(lay, cifra, xc, yy + 3, 140, 14, "Montserrat ExtraBold", 28, ROJO if j == 0 else INK)
        etiqueta(lay, texto, xc, yy + 17, 140, 10, "Montserrat", 9, TEXT2)
    exportar(lay, f"{n}B_{k}_cambio")

    lay = nueva_lamina(f"{n}C · {nombre} · dimensiones del V2", f"ILSIS V2 · {nombre} · dimensiones",
                       SUBTITULOS[k][2],
                       "Decil de cada dimensión y del ILSIS V2 por sector catastral. El decil uno, en rojo, agrupa "
                       "los sectores con mejor puntaje en cada caso.")
    tres_mapas(lay, loc_sin, [(f"{k}_eficiencia_decil", "Eficiencia", SUBTITULOS[k][0]),
                              (f"{k}_equidad_decil", "Equidad", SUBTITULOS[k][1]),
                              (f"{k}_decil_v2", "ILSIS V2", "Puntaje final del índice")], grupo, "Decil")
    exportar(lay, f"{n}C_{k}_dimensiones")

proyecto.write(str(PROYECTO))
print("Proyecto:", PROYECTO)
print("Láminas:", ", ".join(sorted(p.name for p in LAMINAS.iterdir())))
app.exitQgis()
