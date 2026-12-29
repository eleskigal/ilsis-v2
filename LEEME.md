# ILSIS V2 · Índice de Localización de Servicios de Integración Social

Esta carpeta contiene todo lo necesario para calcular el ILSIS V2: el código, los datos de entrada, las pruebas y los resultados de referencia. El ILSIS ordena los 1.109 sectores catastrales urbanos de Bogotá según qué tan favorables son para ubicar o acompañar a la población víctima del conflicto armado en tres etapas de la atención: inmediatez, emergencia e integración local. El ILSIS V2 conserva las variables, los pesos y las reglas del índice publicado por la Consejería de Paz, Víctimas y Reconciliación, que aquí se llama ILSIS V1. Solo cambia la manera de medir la cercanía: el V1 mide en línea recta y el V2 mide el recorrido a pie por las calles, con la malla vial integral de Bogotá (2024).

El código tiene pocos comentarios a propósito, porque toda la explicación está en este documento. Cada función que aparece en el código está descrita en la sección 6, y cada número fijo (tolerancias, pesos, percentiles) está justificado en las secciones 5 y 7.

---

## 1. Inicio rápido

Se necesita Python 3.12 o posterior. Desde esta carpeta (`indice_v2`):

```powershell
python -m pip install -r requirements.txt
```

```powershell
python correr_ilsis.py
```

`correr_ilsis.py`, en la raíz de la carpeta, es el archivo que corre el índice; no tiene lógica propia, solo llama al paquete `ilsis_v2`. Puede ejecutarse desde cualquier carpeta indicando su ruta completa (por ejemplo `python D:\Distrito\Localizacion\indice_v2\correr_ilsis.py`) o abriéndolo y ejecutándolo en un editor como VS Code o Spyder, y los resultados siempre quedan en `indice_v2/resultados/`. La forma `python -m ilsis_v2` hace exactamente lo mismo, pero exige estar dentro de `indice_v2`.

La corrida calcula el índice y después prepara los mapas (sección 11). La primera vez tarda alrededor de un minuto, porque construye la red de calles y calcula las distancias de dos versiones (el ILSIS V2 y el paso intermedio, que solo se usa en los mapas); las siguientes tardan unos 30 segundos, porque reutilizan las distancias guardadas en `intermedios/`, y unos 11 segundos con `--sin-mapas`. Los resultados quedan en `resultados/`.

Para armar el proyecto de QGIS y exportar las láminas de mapas, después de la corrida anterior y con QGIS 3.38 instalado, se ejecuta con el Python de QGIS:

```powershell
& "C:\Program Files\QGIS 3.38.1\bin\python-qgis.bat" qgis\crear_proyecto_qgis.py
```

Opciones de la línea de comandos, que se agregan después del nombre del archivo (por ejemplo `python correr_ilsis.py --sin-cache`):

| Opción | Efecto |
|---|---|
| `--sin-cache` | Recalcula las distancias aunque ya estén guardadas. |
| `--sin-mapas` | Calcula solo el índice, sin la capa de mapas ni las imágenes. |
| `--origen centroide` | Mide desde el centroide de cada sector en todos los casos, sin usar el punto interior (sección 5.1). |
| `--cruces ninguno` o `--cruces todos` | Cambia qué cruces de calles se unen al reparar la malla (sección 5.3). |
| `--nivel DEBUG` | Muestra el detalle de cada control y de cada distancia en el registro. |
| `--ayuda` | Muestra la ayuda. |

La corrida devuelve el código 0 si termina bien y 1 si un insumo falta o un control grave falla; en ese caso el mensaje de error dice qué pasó y dónde.

Para correr las pruebas (unos 40 segundos):

```powershell
python -m unittest pruebas.test_ilsis_v2 -v
```

Desde Python o un notebook, con esta carpeta como directorio de trabajo:

```python
from ilsis_v2 import Parametros, configurar_registro, ejecutar

configurar_registro("INFO")
res = ejecutar(Parametros())
res.etapas["inmediatez"]      # tabla de Polars con un sector por fila
res.bitacora.resumen()        # conteo de controles, avisos y fallos
```

---

## 2. Estructura de la carpeta

```
indice_v2/
├── LEEME.md                  este documento
├── requirements.txt          versiones de las bibliotecas con que se validó
├── correr_ilsis.py           ejecutor: el archivo que se corre para calcular el índice y los mapas
├── qgis/
│   ├── crear_proyecto_qgis.py  arma el proyecto de QGIS y exporta las láminas (Python de QGIS)
│   └── ILSIS_V2.qgz          proyecto de QGIS, con rutas relativas a resultados/mapas
├── ilsis_v2/                 el código (paquete de Python)
│   ├── __main__.py           línea de comandos
│   ├── config.py             etapas, variables, pesos, parámetros y rutas
│   ├── insumos.py            lectura de los libros de Excel del ILSIS
│   ├── geo.py                puntos de origen y capas de destino
│   ├── red.py                red de calles y distancias caminando
│   ├── calculo.py            normalización, agregación, orden y deciles
│   ├── controles.py          controles de calidad y bitácora
│   ├── salidas.py            Parquet y libro de Excel de resultados
│   ├── mapas.py              capa geográfica, colores e imágenes de los mapas
│   ├── visor.py              datos del visor interactivo «Ruta ILSIS V2»
│   ├── visor.html            página del visor (plantilla que se copia a resultados/visor)
│   ├── flujo.py              orquesta la corrida, el caché y el manifiesto
│   ├── registro.py           registro de ejecución (logging)
│   └── errores.py            tipos de error
├── datos/                    insumos (no se modifican nunca)
│   ├── libros_ilsis/         los tres libros de Excel del ILSIS V1
│   ├── sectores/             sectores catastrales (UAECD, versión 12.22)
│   ├── malla/                malla vial integral de Bogotá (2024)
│   └── destinos/             vías, corazones productivos y servicios
├── pruebas/
│   ├── test_ilsis_v2.py      29 pruebas
│   └── referencia/           resultados validados con que se comparan las corridas
├── intermedios/              se crea al correr: distancias guardadas (caché)
└── resultados/               se crea al correr: índice, libro de Excel, manifiesto, registros y mapas/
```

Las rutas se calculan a partir de la ubicación de `config.py`, de modo que la carpeta puede moverse o copiarse a otro equipo sin cambiar nada. Las carpetas `intermedios/` y `resultados/` pueden borrarse; se regeneran en la siguiente corrida.

---

## 3. Datos de entrada

El código solo lee estos archivos y nunca los modifica.

| Archivo en `datos/` | Contenido | Fuente | Para qué se usa |
|---|---|---|---|
| `libros_ilsis/ILSIS INMEDIATEZ.xlsx` | Hoja final «VERSION 04052026» y hojas de insumos | Consejería de Paz, Víctimas y Reconciliación | Universo de sectores, tasas de seguridad, diversidad, arriendo |
| `libros_ilsis/ILSIS EMERGENCIA.xlsx` | Hoja final «VERSION 04052026» y hojas de insumos | Consejería | Igual que inmediatez |
| `libros_ilsis/ILSIS INTEGRACIÓN LOCAL.1.xlsx` | Hoja final «Hoja1» y hojas de insumos | Consejería | Igual, más víctimas, Sisbén A y B, SSV y PIMI |
| `sectores/SECTOR.shp` | Polígonos de los sectores catastrales, columna `SCACODIGO` | UAECD, versión 12.22 | Punto de origen de cada sector |
| `malla/Malla_Vial_Integral_Bogota_D_C.shp` | Tramos de calles, columna `MVITIPO` (tipo de vía) | Malla vial integral de Bogotá, 2024 | Red caminable |
| `destinos/Vias principales.shp` | Vías principales | Libro ILSIS (Datos Bogotá) | Variable `vias` |
| `destinos/CorazonProductivo.shp` | Corazones productivos del POT | Datos Abiertos Bogotá (capa usada en el libro ILSIS) | Variable `corazones` |
| `destinos/UO_DIRECTORIO_31082026.shp` | Directorio de unidades operativas de la SDIS, columnas `OSSSimbol` y `ESTADO` | SDIS (corte indicado en el nombre del archivo) | Dieciséis servicios de la SDIS (sección 5.2) |
| `destinos/COLEGIOS.gpkg` | Colegios, columnas `MUNICIPIO` y `SECTOR` | Datos Abiertos | Colegios públicos y privados |
| `destinos/ips.gpkg` | IPS, columna `naturaleza` | Datos Abiertos | IPS públicas y privadas |
| `destinos/centro-de-atencion-distrital-para-la-inclusion-social-cadis.gpkg` | CADIS | Datos Abiertos | Variable `cadis` |
| `destinos/redcade.gpkg` | Red CADE | Datos Abiertos | Variable `cade` |
| `destinos/CASAS DE JUSTICIA.gpkg` | Casas de justicia | Datos Abiertos | Variable `justicia` |
| `destinos/casacultura.gpkg` | Casas de cultura | Datos Abiertos | Variable `cultura` |

Los libros de Excel aportan todo lo que no es una distancia: las seis tasas de seguridad, el índice de diversidad socioeconómica, las tres variables de población de integración local, el arriendo y la marca PIMI. Las distancias que traen los libros (medidas en línea recta) no se usan: se reemplazan por las distancias caminando que calcula el código.

---

## 4. Qué produce

Todo queda en `resultados/`:

| Archivo | Contenido |
|---|---|
| `ilsis_v2_inmediatez.parquet`, `ilsis_v2_emergencia.parquet`, `ilsis_v2_integracion.parquet` | Una fila por sector (1.109) con todo el cálculo; columnas descritas abajo. |
| `estadisticos_v2_<etapa>.parquet` | Mínimo, máximo y percentiles 50, 75 y 90 de cada variable, usados para normalizar. |
| `ILSIS_V2.xlsx` | Libro de lectura con seis hojas: Resumen, una hoja por etapa ordenada por puesto, Distancias (recorrido frente a línea recta por servicio) y Controles. |
| `ILSIS_V2_manifiesto.json` | Registro de la corrida: versión, parámetros, archivos de entrada con tamaño y fecha, versiones de las bibliotecas, estadísticas de la reparación de la malla, resultados resumidos, los controles uno por uno y los tiempos. |
| `registros/ilsis_v2_<fecha>.log` | Registro de ejecución de cada corrida por consola. |
| `mapas/ilsis_v2_mapas.gpkg` | Capa geográfica para QGIS u otro SIG (sección 11). |
| `mapas/estilo_mapas.json` | Colores de los deciles y cifras que usan las láminas. |
| `mapas/png/*.png` | 24 mapas sin texto, a 300 ppp y fondo transparente, para componer presentaciones o documentos. |
| `visor/index.html`, `visor/mapa.html`, `visor/datos.js` y `visor/red.js` | Visor «Ruta ILSIS V2» (sección 12): `index.html` es la guía «Cómo funciona», que se ve al entrar, y `mapa.html` es el mapa. |
| `mapas/laminas/*.png` y `*.pdf` | Nueve láminas de 16:9 listas para presentar; las produce el script de QGIS. |

Columnas de cada `ilsis_v2_<etapa>.parquet`, en orden:

| Columnas | Significado |
|---|---|
| `fila_excel` | Fila del sector en la hoja final del libro de Excel (2 a 1110), para rastrearlo. |
| `cod_sca`, `cod_sca_txt` | Código del sector catastral, como número y como texto de seis dígitos. |
| `nombre_sca`, `cod_localidad`, `localidad` | Nombre del sector y localidad. |
| una columna por variable (`vias`, `corazones`, `homicidios`, …) | Valor bruto: metros caminando en distancias; tasa, índice o proporción en las demás. |
| `n_<variable>` | Puntaje de la variable entre 0 y 1 (sección 5.7). |
| `seguridad`, `servicios`, `eficiencia`, `equidad`, `ilsis` | Componentes y puntaje final entre 0 y 1 (sección 5.8). |
| `eficiencia_orden`, `eficiencia_decil`, `equidad_orden`, `equidad_decil` | Puesto y decil de cada dimensión por separado. |
| `orden`, `decil` | Puesto (1 = mejor) y decil (1 = mejor) del ILSIS. |
| `ilsis_100` | ILSIS en escala de 0 a 100. |
| solo inmediatez: `arriendo_2021`, `arriendo_2026`, `disponible_a` … `disponible_d` | Arriendo promedio del sector, llevado a 2026, y si cabe en cada tipología de la ayuda (sección 5.6). |
| solo integración local: `pimi` | Si el sector tiene intervención PIMI de mejoramiento de barrios. |

---

## 5. Cómo funciona, paso a paso

La corrida (`flujo.ejecutar`) hace siempre lo mismo: obtiene las distancias caminando de cada sector a cada destino, ya sea calculándolas o leyéndolas del caché; luego, para cada etapa, lee los libros de Excel, reemplaza las distancias, normaliza, agrega, ordena y agrupa en deciles; y al final escribe los resultados y el manifiesto. En cada paso aplica controles de calidad (sección 5.10).

### 5.1 Punto de origen de cada sector

Cada sector catastral es un polígono, y para medir una distancia se necesita un punto. Se usa el centroide del polígono, igual que en el V1. Sin embargo, en sectores alargados o en forma de L el centroide cae fuera del propio polígono; en la versión 12.22 eso ocurre en 23 sectores del universo, y medir desde un punto que no pertenece al sector no tiene sentido. Por eso, con `origen="interior"` (el valor por defecto), en esos casos se usa un punto que está garantizado dentro del polígono (`representative_point` de Shapely). En los demás sectores el origen sigue siendo el centroide.

Antes de calcular el origen se revisa que los polígonos sean válidos. El sector 201317 tiene un borde que se cruza a sí mismo; el código lo repara con `make_valid` y lo deja registrado como aviso.

### 5.2 Capas de destino

`geo.CATALOGO` dice de qué archivo sale cada destino y qué filas se toman. Los filtros reproducen los conteos de las hojas de insumos de los libros del V1:

| Destino | Archivo | Filas que se toman |
|---|---|---|
| `vias`, `corazones`, `cadis`, `cade`, `justicia`, `cultura` | su propio archivo | todas |
| `abrazar`, `amar`, `transitorio`, `crecer`, `integrarte`, `juventud`, `proteger`, `comisarias`, `lavanderias`, `comedores`, `lgbti`, `arte_cuidarte` | directorio de la SDIS | `OSSSimbol` contiene el nombre del servicio |
| `atrapasuenos`, `jardines`, `cdc`, `centro_dia` | directorio de la SDIS | lo mismo, y además `ESTADO` = «ACTIVA OPERANDO» |
| `colegios_pub`, `colegios_priv` | `COLEGIOS.gpkg` | municipio Bogotá; `SECTOR` = «OFICIAL» para públicos y distinto para privados |
| `ips_pub`, `ips_priv` | `ips.gpkg` | `naturaleza` contiene «blica» (pública) o «Privada» |

Todas las capas se llevan al sistema de coordenadas `EPSG:3116` (MAGNA-SIRGAS Bogotá, en metros), se descartan las geometrías vacías y se reparan las inválidas.

### 5.3 Red de calles (`red.construir_red`)

La malla vial tiene errores de dibujo que, sin reparar, desconectan calles y obligan a rodeos que no existen. La reparación hace tres cosas:

- **Cruces en T.** Si el extremo de una calle que no conecta con nada (un callejón sin salida en el dibujo) queda a menos de 2 m (`tolerancia_t_m`) del interior de otra calle, se parte esa otra calle en el punto de contacto y, si no se tocan, se agrega un pequeño conector. En la malla 2024 se unieron 460 casos.
- **Cruces sin nodo.** Dos tramos que se cruzan sin compartir un nodo se parten en el cruce, pero solo cuando ambos son vías locales: calles (CL), carreras (KR), transversales (TV) y diagonales (DG), según la columna `MVITIPO`. Los cruces en que interviene una avenida no se unen, porque pueden ser puentes o deprimidos por donde no se cambia de vía a pie. Se unieron 110.
- **Nodos casi iguales.** Los extremos de tramos que coinciden al centímetro (`decimales_nodo=2`) se tratan como el mismo nodo, y los nodos distintos a menos de 1 m (`tolerancia_nodo_m`) se fusionan en su punto medio. Se fusionaron 398 pares.

Con los tramos reparados se arma un grafo no dirigido cuyo peso es la longitud de cada tramo en metros. Si entre dos nodos hay varios tramos paralelos, se conserva el más corto (227 pares en la malla 2024). Por último, se conserva solo el componente conectado más grande de la red, que reúne 93.124 de 93.422 nodos (99,7%); los fragmentos sueltos se descartan porque no llevan a ninguna parte.

### 5.4 Distancias caminando (`red.distancia_a_capa`)

Para cada capa de destino se calcula, en una sola búsqueda, la distancia desde todos los destinos a todos los nodos de la red. El truco es agregar un nodo ficticio unido a todos los nodos de destino y correr el algoritmo de Dijkstra desde ese nodo: la distancia del nodo ficticio a cualquier nodo es la distancia al destino más cercano. A cada unión se le suma una cantidad mínima (`EPS_DESTINO = 0,000001 m`) porque la biblioteca de grafos ignora las aristas de peso cero.

Los destinos entran a la red así:

- **Puntos** (la mayoría de los servicios): por los nodos cercanos, con el tramo punto–nodo sumado.
- **Líneas y polígonos** (vías principales y corazones productivos): por todos los nodos que están a menos de 20 m (`tolerancia_destino_m`) de la geometría y, para que ninguna quede sin conexión, también por el nodo más cercano a su punto representativo. Si un nodo toca varios destinos, se queda con la menor distancia.

El origen de cada sector sale a la red por sus nodos más cercanos: hasta 8 (`k_salidas`), siempre que no estén más de 50 m (`margen_salida_m`) más lejos que el más cercano. Se elige la salida que da el recorrido total más corto, y la distancia final suma tres partes: del origen al nodo de salida, el recorrido por la red y del nodo de llegada al destino.

Dos reglas cierran el cálculo. Si el origen está dentro de un polígono de destino, la distancia es cero. Además, la distancia caminando nunca puede quedar por debajo de la línea recta; si por la geometría de la red resultara menor, se lleva a la línea recta y se cuenta en el diagnóstico (columna `ajustados_a_recta`). En la corrida de referencia no hubo ningún caso.

### 5.5 Caché de distancias

Calcular las distancias es el paso más lento. Por eso se guardan en `intermedios/distancias_v2_<versión>_<huella>.parquet`, junto con un diagnóstico por variable y un JSON con las estadísticas de la red y los controles de esa corrida. La huella combina la versión del código, los parámetros de la red y el tamaño y la fecha de modificación de cada archivo geográfico de entrada, incluidos los archivos complementarios de cada shapefile. Si cualquiera cambia, cambia la huella y las distancias se recalculan. Al leer el caché, el código vuelve a revisar que los códigos de sector sean únicos y que las distancias sean finitas y no negativas, y si el archivo está dañado lo recalcula.

### 5.6 Lectura de los libros de Excel (`insumos.py`)

Los libros se leen una sola vez cada uno, en modo de solo lectura y con los valores ya calculados por Excel. El universo son las filas 2 a 1110 de la hoja final de cada libro: 1.109 sectores con código, nombre y localidad.

Cada variable de `config.py` dice de qué hoja y de qué columna sale. Cuando la hoja es «PRINCIPAL», el valor está pegado directamente en la hoja final (tasas de seguridad y SSV). En las demás, el valor se busca por código de sector en la hoja de insumos, tomando la primera coincidencia, que es lo mismo que hacía la fórmula `XLOOKUP` del libro. La columna de la llave en cada hoja de insumos está en `LLAVE_HOJA` (siempre la columna B).

Dos insumos adicionales no entran al índice, pero acompañan los resultados:

- **Arriendo (inmediatez).** De la hoja `BLOQUEOARRIENDO` se toma el arriendo promedio de 2021 por sector y se lleva a 2026 multiplicándolo por la inflación acumulada (IPC) de 2022 a 2026 de la misma hoja. Luego se compara con el monto de cada tipología de ayuda (A a D) y la columna `disponible_<tipología>` dice si el arriendo proyectado cabe en ese monto.
- **PIMI (integración local).** De la hoja `PIMI` se toman los sectores con intervención de mejoramiento integral de barrios.

### 5.7 Normalización: de la variable al puntaje

Para sumar metros, tasas y porcentajes, cada variable se convierte en un puntaje entre 0 y 1 con una de estas reglas, según el campo `norma` de cada variable en `config.py`:

| Norma | Fórmula | Se usa en |
|---|---|---|
| `inv_p90` | máx(0; (x − P90) / (mín − P90)) | Distancias y tasas de seguridad: menos es mejor, y por encima del percentil 90 el puntaje es 0 |
| `inv_p75` | máx(0; (x − P75) / (mín − P75)) | Riñas, colegios privados, IPS privadas y comedores de integración local |
| `inv_max` | (x − máx) / (mín − máx) | Diversidad y dos servicios con muy pocos puntos (cuidado transitorio y Centros Proteger) |
| `dir_p50` | mín(1; (x − mín) / (P50 − mín)) | Concentración de víctimas: más es mejor, con tope en el percentil 50 |
| `dir_p75` | mín(1; (x − mín) / (P75 − mín)) | Población en grupos A y B del Sisbén |
| `dir_p90` | mín(1; (x − mín) / (P90 − mín)) | Población que no supera la subsistencia (SSV) |

El tope en el percentil evita que unos pocos sectores muy alejados o muy extremos aplanen las diferencias entre los demás. Los percentiles se calculan como Stata (`summarize, detail`): cuando la posición n·p es exacta se promedian los dos valores vecinos, lo que en NumPy es el método `averaged_inverted_cdf`, y se redondean a 7 cifras significativas, como aparecen en los libros del V1. Los percentiles se recalculan con las distancias caminando, igual que el libro original los calculaba con las suyas.

### 5.8 Agregación: de los puntajes al índice

Los pesos están en `config.PONDERACIONES` y son los de las fórmulas de los libros del V1. Primero se calculan dos componentes comunes: seguridad, que es el promedio simple de las seis tasas, y servicios, que es la suma de los puntajes de cada servicio multiplicados por su prioridad (alta = 1, media = 0,5) y dividida por el número de servicios de la etapa (18 en inmediatez, 23 en emergencia y 21 en integración local). Por esa regla del libro, servicios no llega a 1 aunque un sector esté al lado de todo.

| Componente | Inmediatez y emergencia | Integración local |
|---|---|---|
| Eficiencia | (0,1·vías + 0,2·corazones + 0,1·diversidad) / 0,4 | (0,075·vías + 0,075·corazones + 0,075·seguridad + 0,075·diversidad + 0,2·servicios) / 0,5 |
| Equidad | servicios | 0,1667·(víctimas + Sisbén A y B + SSV) / 0,5 |
| ILSIS | 0,4·eficiencia + 0,4·equidad + 0,2·seguridad | (eficiencia + equidad) / 2 |

En integración local los tres pesos de población son 0,1667, como en el libro, y suman 1,0002 en lugar de 1. El V2 conserva ese redondeo para no alterar el índice y lo registra como aviso. Por la misma razón, el control de rango de los componentes admite una holgura de 0,0002 por encima de 1.

La prioridad de cada servicio por etapa está en `config.py`, en el cuarto argumento de cada `_serv(...)`.

### 5.9 Orden y deciles

Los sectores se ordenan de mayor a menor puntaje: el puesto 1 es el más favorable. Si dos sectores empatan, se respeta el orden de las filas del libro. El decil es ⌈10 · puesto / n⌉, calculado con números enteros como (10 · puesto + n − 1) // n. Hacerlo con decimales, como puesto / (n / 10), parece equivalente, pero por el redondeo de la máquina produce un decil 11 en el último puesto para muchos tamaños de universo. Con n = 1.109 los deciles tienen 110 u 111 sectores, y el decil 1 reúne los 110 primeros. Los sectores sin puntaje, si los hubiera, quedan sin puesto ni decil. El mismo procedimiento se aplica por separado a la eficiencia y a la equidad.

### 5.10 Controles de calidad

Cada control queda en la bitácora de la corrida, que se guarda en el manifiesto y en la hoja «Controles» del libro de Excel. Hay dos severidades: un control **bloqueante** que falla detiene la corrida con un `ErrorControl`, porque un índice con ese defecto estaría mal; un **aviso** se registra y la corrida sigue.

| Control | Ámbito | Severidad |
|---|---|---|
| Geometrías válidas | sectores y cada capa | aviso |
| Código de sector único | sectores, insumos, distancias, resultados | bloqueante |
| Origen dentro del sector | sectores | bloqueante |
| Capa con elementos | cada capa de destino | bloqueante |
| Componente principal con al menos 90% de los nodos | red | aviso |
| Caminando ≥ línea recta | cada variable de distancia | bloqueante |
| Recorridos ajustados a la recta ≤ 5% | cada variable de distancia | aviso |
| Distancias finitas y no negativas | distancias | bloqueante |
| Pesos suman 1 | cada componente (salvo servicios) | aviso si la diferencia es menor que 0,001; bloqueante si no |
| Términos de cada fórmula definidos | cada componente | bloqueante |
| 1.109 sectores, todos presentes, sin nulos | insumos de cada etapa | bloqueante |
| Percentil de corte distinto del mínimo | cada etapa | bloqueante |
| Puntajes y componentes entre 0 y 1 (nulos y NaN cuentan como error) | cada etapa | bloqueante |
| Puesto 1…n sin huecos, diez deciles de igual tamaño (±1), puesto coherente con el puntaje | cada etapa | bloqueante |

Una corrida completa sin caché aplica 169 controles; con caché son 171, porque incorpora los de la corrida que calculó las distancias y vuelve a revisar el archivo guardado. La corrida de referencia termina con dos avisos conocidos: el sector 201317 reparado y los pesos de población de integración local que suman 1,0002.

### 5.11 Libro de Excel y manifiesto

El libro `ILSIS_V2.xlsx` se escribe primero con el nombre `~ILSIS_V2.xlsx` y solo al final reemplaza al anterior; si algo falla o el libro anterior está abierto en Excel, el anterior queda intacto y el mensaje de error lo dice. Las tablas siguen el formato APA 7 (número, título en cursiva, nota y fuente debajo) con la tipografía del manual de diseño (Montserrat y Oswald).

---

## 6. Módulos y funciones

Esta sección reemplaza los comentarios del código: para cada función dice qué recibe, qué hace y qué devuelve.

### `config.py`

| Nombre | Qué es |
|---|---|
| `VERSION` | Versión del código (2.0.1). Entra en la huella del caché. |
| `RAIZ`, `DIR_DATOS`, `DIR_LIBROS`, `DIR_DESTINOS` | Rutas de la carpeta, calculadas desde la ubicación del archivo. |
| `N_SCA` | Tamaño del universo: 1.109 sectores. |
| `NORMAS`, `LLAVE_HOJA`, `METODOS_PERCENTIL` | Reglas de normalización admitidas, columna llave de cada hoja de insumos y métodos de percentil válidos. |
| `Variable` | Una variable: clave, etiqueta, hoja y columna del libro, norma, grupo (vías, corazones, diversidad, seguridad, servicios, equidad) y peso dentro de su grupo. |
| `Etapa` | Una etapa: clave, nombre, archivo de Excel, hoja final, variables y número de servicios. |
| `INMEDIATEZ`, `EMERGENCIA`, `INTEGRACION`, `ETAPAS` | Definición de las tres etapas, transcrita de las fórmulas de los libros del V1. |
| `Componente`, `Ponderacion` | Un componente es Σ peso · término / divisor; una ponderación es la lista de componentes de una etapa en orden de cálculo, y el último es el ILSIS. `suma_pesos()` da la suma de pesos sobre el divisor. |
| `_seguridad`, `_servicios`, `_ponderacion`, `PONDERACIONES` | Construyen las fórmulas de la sección 5.8 para cada etapa. `_servicios` comprueba que el número de servicios coincida con el divisor. |
| `Parametros` | Todo lo que define una corrida (sección 7). Es inmutable y valida sus valores al crearse. `como_dict()` lo convierte a JSON con rutas relativas y `parametros_red()` devuelve solo lo que afecta las distancias. |
| `relativa(ruta)` | Ruta relativa a la carpeta del proyecto, para el manifiesto. |

### `insumos.py`

| Función | Qué hace |
|---|---|
| `leer_libro(archivo)` | Lee un libro completo, una sola vez (queda en memoria), y devuelve sus hojas como filas de valores. |
| `hoja(archivo, nombre)` | Convierte una hoja en tabla de Polars con dos columnas por cada columna de Excel: `<letra>__num` (valor numérico) y `<letra>__txt` (texto). |
| `universo(etapa)` | Los 1.109 sectores de la hoja final con fila, código, nombre y localidad; falla si hay códigos repetidos. |
| `insumo(etapa, hoja, columna)` | Valor de una columna por código de sector, replicando el `XLOOKUP` del libro (sección 5.6). |
| `tabla_insumos(etapa)` | El universo con todas las variables de la etapa en bruto, una columna por variable. |
| `arriendo(etapa)` | Arriendo 2021 y 2026 y disponibilidad por tipología (sección 5.6). |
| `pimi(etapa)` | Sectores con intervención PIMI. |

### `geo.py`

| Nombre | Qué hace |
|---|---|
| `Capa`, `CATALOGO` | Archivo y filtro de cada destino (sección 5.2). |
| `_uo`, `_colegios`, `_ips` | Construyen los filtros del directorio de la SDIS, de colegios y de IPS. |
| `_leer(ruta)` | Lee una capa y falla con un mensaje claro si no existe, no se puede leer o no declara sistema de coordenadas. |
| `_reparar_geometrias(g, ámbito, bitácora)` | Repara geometrías inválidas y lo registra como aviso. |
| `sectores(p, bitácora)` | Punto de origen de cada sector (sección 5.1), con su código. |
| `origen_fuera(p)` | Códigos de los sectores cuyo centroide cae fuera del polígono (los 23 que cambian de origen). |
| `capas(p, bitácora, claves)` | Lee, filtra, proyecta y limpia las capas de destino; devuelve un diccionario clave → capa. |

### `red.py`

| Nombre | Qué hace |
|---|---|
| `Red` | La red construida: grafo, coordenadas de los nodos, índice espacial, estadísticas de reparación y parámetros de conexión. `salidas(xy)` devuelve, para cada punto, los nodos por los que puede entrar o salir de la red y su distancia (infinito si no son válidos). |
| `_extremos` | Nodo inicial y final de cada tramo, con las coordenadas redondeadas al centímetro. |
| `_cruces_en_t`, `_cruces_sin_nodo`, `_reparar` | Reparación de la malla (sección 5.3). |
| `_fusionar_nodos` | Une los nodos distintos a menos de 1 m. |
| `leer_malla(p)` | Lee la malla, solo con la columna `MVITIPO`. |
| `construir_red(p, fuente, bitácora)` | Construye la red desde la malla de `p` o desde un GeoDataFrame de líneas que se pase en `fuente` (así funcionan las pruebas). |
| `_minimo_por_nodo`, `_destinos` | Nodos por los que entra cada destino y su menor tramo (sección 5.4). |
| `distancia_a_capa(red, orígenes, capa)` | Distancia caminando de cada origen al destino más cercano de una capa. Devuelve `d_red` (caminando), `d_recta`, `tramo_origen`, `dentro` y `ajustado`. |
| `distancias_caminando(red, orígenes, capas, bitácora)` | Aplica lo anterior a todas las capas y devuelve la tabla sector × variable y un diagnóstico por variable: número de destinos, razón mediana caminando/recta, recorridos ajustados y diferencias mediana y P90 en metros. |

### `calculo.py`

| Función | Qué hace |
|---|---|
| `percentil(valores, p, método, cifras)` | Percentil al estilo Stata, redondeado a cifras significativas (sección 5.7). |
| `estadisticos(df, etapa, p)` | Mínimo, máximo y percentiles 50, 75 y 90 de cada variable. |
| `expr_norma(clave, norma, est)` | Expresión de Polars con la fórmula de normalización de la sección 5.7. |
| `normalizar(df, etapa, est)` | Agrega las columnas `n_<variable>`. |
| `agregar(df, ponderación)` | Calcula los componentes en orden (sección 5.8). |
| `ordenar(df, columna, prefijo)` | Agrega puesto y decil (sección 5.9). |
| `insumos_con_distancias(etapa, distancias, bitácora)` | Lee los libros y reemplaza las distancias en línea recta por las caminando, con sus controles. |
| `calcular_etapa(etapa, distancias, p, bitácora)` | Todo el cálculo de una etapa; devuelve la tabla por sector y los estadísticos. |

### `controles.py`

`Bitacora` acumula los controles: `registrar(...)` agrega uno y lanza `ErrorControl` si es bloqueante y falla; `avisos` y `fallidos` los filtran; `incorporar(...)` agrega controles ya evaluados (los del caché); `resumen()`, `como_lista()` y `como_tabla()` los devuelven en distintos formatos. Las demás funciones son los controles de la tabla de la sección 5.10, uno por función, con nombres que dicen lo que revisan.

### `flujo.py`

| Nombre | Qué hace |
|---|---|
| `ResultadoV2` | Lo que devuelve una corrida: parámetros, distancias, diagnóstico, tabla por etapa, estadísticos, bitácora, reparación de la malla, tiempos y archivos escritos. |
| `insumos_geograficos(p)`, `huella(p)` | Archivos que determinan las distancias y huella del caché (sección 5.5). |
| `calcular_distancias(p, bitácora)` | Distancias desde el caché o calculadas de cero. |
| `distancias(p)` | Atajo para obtener solo las distancias, por ejemplo en un notebook. |
| `escribir_manifiesto(res, ruta)` | Escribe el manifiesto JSON. |
| `ejecutar(p, escribir)` | Corre todo. Con `escribir=False` no deja archivos en `resultados/` (lo usan las pruebas). |

### `mapas.py`

| Nombre | Qué hace |
|---|---|
| `rampa`, `DECILES` | Diez colores del rojo Bogotá (#E4032E, decil 1) al tinte claro (#FDEEF1, decil 10), interpolados en el espacio de color CIELAB para que cada decil se distinga por luminosidad y no solo por tono. |
| `ilsis_v1(etapa)` | Puntaje publicado del V1, leído de la hoja final del libro (columna BP, BZ o CB según la etapa), con su puesto y decil calculados con la misma regla del V2. |
| `grupos_pobreza(df)` | Clasifica los sectores de integración local en dos grupos del cruce entre el ILSIS V2 y la concentración de población en grupos A y B del Sisbén (sección 11). |
| `tabla_mapas(res, intermedio)` | Reúne por sector los deciles de las tres versiones, las dimensiones, el cambio V1 → V2 y las variables de arriendo, PIMI y pobreza, y calcula las cifras de las láminas. |
| `escribir(res)` | Calcula el paso intermedio, escribe la capa geográfica, el archivo de estilo y las imágenes. |
| `imagenes(capa, loc, destino)` | Dibuja los 24 mapas PNG con Matplotlib. |

### `visor.py`

| Nombre | Qué hace |
|---|---|
| `datos_visor(res, capa, loc)` | Reúne por sector el contorno simplificado, el punto de partida exacto, los puntajes, deciles y componentes de cada etapa, las distancias caminando y los sectores vecinos a menos de 2 km; por etapa agrega el modelo del índice (variables con su norma, mínimos, máximos y percentiles, ponderaciones y valores de las variables que no son distancias) para que la página pueda desglosar y recalcular el puntaje. |
| `_trazo(geom, x0, y1)` | Convierte un polígono en un trazo SVG, en unidades de 10 m con el norte arriba. |
| `_red(p, capas)` | Construye la malla vial reparada con `red.construir_red` y los nodos de destino de cada capa con `red._destinos`; guarda el resultado en `intermedios/visor_red_<huella>.npz` para no reconstruirla en cada corrida. |
| `datos_red(res, capas, x0, y1)` | Empaqueta para el navegador los nodos, tramos y longitudes de la malla, los destinos de cada capa, los puntos de los servicios y las vías principales simplificadas a 3 m. |
| `escribir(res, capa, loc, destino)` | Escribe `datos.js` y `red.js`, copia `metodo.html` como `index.html` (guía de entrada) y `visor.html` como `mapa.html`. |

### `salidas.py`, `registro.py`, `errores.py` y `__main__.py`

`salidas.escribir(res)` escribe los Parquet y el libro de Excel, y `agregar_hoja(...)` da formato a cada hoja. `registro.configurar_registro(nivel, archivo)` envía el registro a la consola y, si se indica, a un archivo; llamarla dos veces no duplica los mensajes. `registro.cronometrado` es un decorador que registra cuánto tarda cada paso y si falla. Los errores son `ErrorConfiguracion` (parámetros o pesos mal definidos), `ErrorInsumo` (un archivo falta o no trae lo esperado), `ErrorRed` (la red no se puede construir) y `ErrorControl` (un control bloqueante falló); todos heredan de `ErrorILSIS`. `__main__.py` es la línea de comandos de la sección 1, y `correr_ilsis.py`, fuera del paquete, la invoca.

---

## 7. Parámetros

Todos se pasan al crear `Parametros(...)`. Los valores por defecto son los que producen el índice de referencia.

| Parámetro | Por defecto | Significado |
|---|---|---|
| `version_sca` | `"v1222"` | Etiqueta de la versión de sectores; entra en el nombre del caché. |
| `ruta_sectores` | `datos/sectores/SECTOR.shp` | Polígonos de los sectores. |
| `origen` | `"interior"` | `"interior"` usa el punto interior donde el centroide cae afuera; `"centroide"` usa siempre el centroide. |
| `crs` | `"EPSG:3116"` | Sistema de coordenadas en metros para todos los cálculos. |
| `ruta_malla` | `datos/malla/Malla_Vial_Integral_Bogota_D_C.shp` | Malla vial. |
| `reparar_malla` | `True` | Aplica la reparación de la sección 5.3. |
| `cruces` | `"locales"` | Qué cruces sin nodo se unen: `"ninguno"`, `"locales"` o `"todos"`. |
| `tolerancia_t_m` | 2,0 | Distancia máxima, en metros, para unir un extremo sin salida a otra calle. |
| `tolerancia_nodo_m` | 1,0 | Distancia máxima, en metros, para fusionar dos nodos. |
| `tolerancia_destino_m` | 20,0 | Distancia máxima, en metros, de un nodo a una línea o polígono de destino para que sea puerta de entrada. |
| `decimales_nodo` | 2 | Decimales de las coordenadas para decidir que dos extremos son el mismo nodo (2 = centímetro). |
| `k_salidas` | 8 | Número de nodos cercanos por los que puede salir un punto a la red. |
| `margen_salida_m` | 50,0 | Una salida vale si está a lo sumo esto más lejos que la más cercana. |
| `metodo_percentil` | `"averaged_inverted_cdf"` | Método de NumPy para los percentiles (equivale a Stata). |
| `cifras_percentil` | 7 | Cifras significativas de los percentiles. |
| `dir_intermedios` | `intermedios/` | Carpeta del caché. |
| `dir_salidas` | `resultados/` | Carpeta de resultados. |
| `usar_cache` | `True` | Reutiliza las distancias guardadas si la huella coincide. |

---

## 8. Cómo hacer cambios comunes

Para **actualizar un insumo** (por ejemplo, un directorio de la SDIS más reciente), se reemplaza el archivo en `datos/` y se vuelve a correr; la huella detecta el cambio y recalcula las distancias. Si el archivo nuevo tiene otro nombre, se cambia la ruta en `geo.CATALOGO`. Después conviene revisar el conteo de elementos de cada capa en el registro, porque un filtro que deja de encontrar su columna detiene la corrida, pero uno que encuentra menos filas no.

Para **agregar un servicio**, se agrega su capa a `geo.CATALOGO` con una clave nueva y una línea `_serv(...)` en cada etapa de `config.py` donde deba entrar, con su prioridad, y se ajusta `divisor_servicios` de esa etapa al nuevo número de servicios. Como `_serv` exige hoja y columna del libro, para un servicio que no existe en los libros puede usarse cualquier columna: su valor se reemplaza por la distancia caminando.

Para **cambiar un peso**, se edita la fórmula en `config._ponderacion`. El control «pesos suman 1» detiene la corrida si la suma se aleja de 1 en más de 0,001.

Para **cambiar la malla o los sectores**, se reemplazan los archivos o se pasan otras rutas en `Parametros`. Una nueva versión de sectores debe traer la columna `SCACODIGO` y contener los 1.109 códigos del universo de los libros; si falta alguno, el control «cubre el universo» lo dice.

Después de cualquier cambio intencional en los resultados, las pruebas de `ResultadosValidados` fallarán porque comparan con `pruebas/referencia/`. Si el cambio es correcto, se reemplazan los archivos de referencia con los nuevos resultados.

---

## 9. Resultados de referencia

La corrida de referencia (versión 2.0.1, diciembre de 2026, sin caché) produce estos resultados, que son idénticos, columna por columna, a los validados en el proyecto de localización:

| Etapa | Sectores | ILSIS mínimo | ILSIS máximo | Sectores en el decil 1 |
|---|---|---|---|---|
| Inmediatez | 1.109 | 15,7 | 74,9 | 110 |
| Emergencia | 1.109 | 16,0 | 78,2 | 110 |
| Integración local | 1.109 | 7,1 | 87,2 | 110 |

ILSIS en escala de 0 a 100. Fuente: cálculos propios con los libros ILSIS de la Consejería de Paz, Víctimas y Reconciliación, la malla vial integral de Bogotá (2024) y los sectores catastrales v12.22 (UAECD), 2026 (dato preliminar).

La red reparada tiene 93.422 nodos, de los cuales 93.124 forman el componente principal, y se construye a partir de 136.957 tramos. La corrida aplica 169 controles, con 167 superados, dos avisos conocidos y ningún fallo. Además de las pruebas automáticas, el índice se recalculó de forma independiente desde las fórmulas de la sección 5, sin usar este código, y coincidió en todos los sectores con diferencias menores que 0,000000001.

---

## 10. Limitaciones

El V2 hereda las variables del V1 con sus limitaciones, descritas en la nota metodológica; corregirlas cambiaría el índice y requiere una decisión técnica aparte. La malla vial no distingue pendientes ni los lugares donde una vía rápida se puede cruzar a pie, de modo que trata las autopistas como calles caminables. El puesto exacto de un sector depende de los pesos y los cortes elegidos; por eso conviene leer cada decil junto con su vecino y apoyar las decisiones en los sectores que se mantienen arriba de forma estable.

---

## 11. Mapas y proyecto de QGIS

Los mapas se preparan en dos pasos para que el código del índice no dependa de QGIS. El primero lo hace `correr_ilsis.py` con Python corriente (`ilsis_v2/mapas.py`) y deja todo lo que necesita un mapa en `resultados/mapas/`. El segundo lo hace `qgis/crear_proyecto_qgis.py` con el Python que trae QGIS: lee esa carpeta, arma el proyecto `qgis/ILSIS_V2.qgz` y exporta las láminas. El proyecto guarda rutas relativas, así que se abre bien mientras `qgis/` y `resultados/` sigan juntos dentro de `indice_v2`.

La capa `ilsis_v2_mapas.gpkg` (sistema de coordenadas EPSG:3116) tiene dos capas. `localidades` son las 19 localidades, obtenidas al unir los sectores del universo por su localidad. `sectores` son los 1.171 polígonos de la versión 12.22; `universo` vale verdadero en los 1.109 que tiene el índice, y los demás quedan sin datos y se dibujan como «fuera del universo». Cada etapa (`<etapa>` = `inmediatez`, `emergencia` o `integracion`) aporta estas columnas:

| Columna | Significado |
|---|---|
| `<etapa>_decil_v1`, `<etapa>_orden_v1`, `<etapa>_ilsis_v1` | Decil, puesto y puntaje (0 a 100) del ILSIS V1 publicado. |
| `<etapa>_decil_intermedio` | Decil del paso intermedio: distancias caminando desde el centroide, aunque caiga fuera del sector. |
| `<etapa>_decil_v2`, `<etapa>_orden_v2`, `<etapa>_ilsis_v2` | Decil, puesto y puntaje del ILSIS V2. |
| `<etapa>_eficiencia_decil`, `<etapa>_equidad_decil` | Decil de cada dimensión en el V2. |
| `<etapa>_cambio_decil`, `<etapa>_cambio` | Deciles que gana el sector del V1 al V2 (positivo = mejora) y su clase: «Sube», «Baja» o «Mismo decil». |
| `inmediatez_arriendo_a` … `_d` | Si el arriendo proyectado cabe en cada tipología de ayuda (sección 5.6). |
| `integracion_pimi` | Si el sector tiene intervención PIMI. |
| `integracion_grupo_pobreza` | «ILSIS alto, concentración intermedia» (deciles 1 a 3 del ILSIS V2 y 4 a 8 de la concentración de población en grupos A y B del Sisbén) o «Concentración alta, ILSIS intermedio» (deciles 1 a 3 de la concentración y 4 a 7 del ILSIS V2). |

El V1 se toma tal como está publicado en los libros, y su puesto y decil coinciden en todos los sectores con los de la réplica del proyecto de localización. El paso intermedio se calcula con el mismo código del V2 y `origen="centroide"`. Con la corrida de referencia, del V1 al V2 cambian de decil 481 sectores en inmediatez (43%), 499 en emergencia (45%) y 165 en integración local (15%), y del decil 1 del V2 ya estaban en el decil 1 del V1 90, 90 y 102 sectores, respectivamente.

Las imágenes de `mapas/png/` se llaman `<etapa>_<contenido>.png`, donde el contenido es `v1`, `intermedio` o `v2` (deciles de cada versión), `eficiencia` o `equidad` (deciles de cada dimensión del V2), `cambio` (sube en rojo, baja en amarillo, igual en gris), `arriendo_a` … `arriendo_d` (deciles del V2 solo en los sectores donde cabe el arriendo de esa tipología), `pimi` (deciles del V2 solo en sectores PIMI) y `pobreza` (los dos grupos del cruce, en rojo y amarillo). No llevan texto ni leyenda, que se ponen en la pieza donde se usen.

Las láminas de `mapas/laminas/` son tres por etapa: `A`, los deciles del V1, del paso intermedio y del V2 lado a lado; `B`, el mapa del cambio V1 → V2 con sus cifras clave; y `C`, los deciles de la eficiencia, la equidad y el ILSIS V2. Siguen el manual «Reglas de Julián» con el tema Bogotá: título con el mensaje, rojo solo para el decil 1 o el dato principal, Montserrat, Playfair Display y Oswald (deben estar instaladas en Windows para que QGIS las use) y la fuente al pie. En QGIS quedan como diseños de impresión editables, y sus capas, agrupadas por etapa en el panel de capas.

El script de QGIS supone la instalación en `C:\Program Files\QGIS 3.38.1`. Si QGIS está en otra carpeta, se cambia la ruta del comando y se define antes la variable `QGIS_PREFIX_PATH` con la carpeta `apps\qgis` de esa instalación. Durante la exportación QGIS escribe en la consola un aviso de GDAL sobre el controlador PNG que no afecta las láminas.

En el proyecto de localización hay además mapas que clasifican cada cambio de decil como robusto o no, según una simulación de Monte Carlo con pesos y cortes alternativos. Esa simulación no forma parte del cálculo del índice y no se incluye en esta carpeta; aquí el cambio V1 → V2 se muestra sin esa clasificación.

---

## 12. Visor interactivo «Ruta ILSIS V2»

El visor presenta solo el ILSIS V2 con la lógica de una aplicación de navegación y, sobre todo, abre el puntaje para que se entienda de dónde sale. Lo genera `correr_ilsis.py` junto con los mapas (`--sin-mapas` lo omite) en `resultados/visor/`, con tres archivos: `index.html`, la página; `datos.js`, cerca de 900 kB con los resultados y el modelo del índice; y `red.js`, cerca de 5 MB con la malla vial y los destinos. Para abrirlo basta hacer doble clic en `index.html`; no necesita servidor ni conexión, salvo para las fuentes tipográficas, que sin internet se reemplazan por Georgia y Arial. La primera corrida construye la malla para el visor y la guarda en `intermedios/`; las siguientes la reutilizan mientras no cambien los insumos.

La pantalla funciona como una aplicación: en el computador, el mapa y un panel lateral ocupan el alto de la ventana y el panel se desplaza por dentro; en el teléfono, el mapa queda arriba y el panel debajo, con sus pestañas fijas al desplazarse. La barra superior trae la etapa y la fórmula, es decir, cuánto pesa cada componente (en inmediatez y emergencia, 40% eficiencia, 40% equidad y 20% seguridad; en integración local, mitad eficiencia y mitad equidad). Sobre el mapa están el buscador, que encuentra sectores por nombre, localidad o código y se maneja con las flechas, Enter y Esc; el modo («Elegir sector» o «Probar un punto»); los botones de acercar, alejar, ir a la selección y ver la ciudad; y la leyenda, desde la cual se elige colorear por el decil del ILSIS V2 o por el de cada componente. Las calles de la malla vial se marcan más a medida que se acerca.

Un interruptor sobre el mapa, «Mapa / Top 20 en barras», cambia el mapa por un gráfico de barras con los 20 sectores de mayor puntaje según los filtros del ranking; cada barra se parte en lo que aporta cada componente y lleva el puesto en Bogotá, y al tocarla se abre el sector. El panel tiene tres pestañas. «Sector» muestra el sector elegido o el punto de prueba. «Ranking» ordena los sectores por ILSIS V2 en la etapa, con filtro por localidad (el mapa se acerca a ella) y, según la etapa, por tipología de arriendo o por sector PIMI; el mapa deja en gris claro lo que queda fuera del filtro, la lista crece de 25 en 25 y se descarga en CSV. «Comparar» reúne hasta cuatro candidatos, sectores o puntos de prueba, agregados con «+ Agregar a Comparar» y marcados en el mapa con las letras A a D; la tabla da el ILSIS V2, el puesto, los componentes y los minutos a pie de los seis trayectos que más pesan, resalta el mejor valor de cada fila, se recalcula al cambiar de etapa, se descarga en CSV y se conserva en el navegador entre visitas. Al abrir un sector desde el ranking o la comparación, un enlace permite volver a la lista.

La primera visita abre una bienvenida en lenguaje llano que explica qué hace el índice, cómo se lee el puntaje, los tres pasos de uso y un glosario (puntaje, puesto, decil, eficiencia, equidad, seguridad, distancia que ya no suma y minutos a pie); el botón «¿Qué es esto?» la vuelve a abrir. Cada puntaje se acompaña de una frase que lo traduce, por ejemplo «Es un buen lugar para inmediatez: supera a 76 de cada 100 sectores de la ciudad. Lo que más le resta es la distancia a corazones productivos, a 8 min a pie: −8,8 puntos». Las etiquetas de nivel («de los mejores» hasta el 10% superior, «buen lugar» hasta el 30%, «intermedio» hasta el 70% y «menos favorable» por debajo) son una lectura del puesto, no un criterio del índice. Por autorización de Julián, este visor usa vidrio, sombras y degradados suaves como excepción al manual de diseño.

En la pestaña «Sector», la tarjeta da el puntaje, el decil y el puesto y, debajo, «Cómo se arma el puntaje»: una barra de 100 puntos partida por componente, cada componente con lo que pesa, lo que obtiene y la lista de sus variables con su puntaje de 0 a 100 y lo que pesan sobre el total, y un recuadro con las tres variables que más puntos le restan al sector. Siguen los trayectos a pie hasta cada servicio de la etapa, con los minutos, los metros, el puntaje que ese recorrido aporta y la distancia desde la cual daría cero puntos; al tocar uno, el mapa resalta su ruta por las calles. Al final aparecen hasta tres sectores cercanos, a menos de 2 km, con mejor puntaje.

El botón «Probar un punto» responde a la pregunta de qué tan favorable sería otro lugar para que se ubique un hogar víctima. Al tocar cualquier punto del mapa, la página calcula las rutas a pie desde allí con el mismo método del índice (las 8 salidas más cercanas a la malla dentro de 50 m y el camino más corto hasta el destino más cercano de cada capa), normaliza las distancias con los mismos mínimos, máximos y percentiles de los 1.109 sectores, toma la seguridad y las demás variables que no son distancias del sector donde cae el punto y entrega el puntaje estimado, el puesto que tendría y la diferencia con el sector de referencia, componente por componente y trayecto por trayecto. Es una estimación: los percentiles no se recalculan y, en los corazones productivos, el visor no aplica la regla de distancia cero para un punto que cae dentro de uno, porque no lleva esos polígonos.

La réplica se comprobó desde los puntos de partida de los 1.109 sectores: las distancias calculadas en el navegador coinciden con las del índice con una diferencia mediana de 0,3 m en todas las capas salvo los corazones productivos, donde 50 sectores difieren por la regla anterior; el puntaje recalculado coincide con el oficial con diferencias de hasta 0,006 puntos en el 95% de los casos y de 1,5 puntos como máximo. La comprobación puede repetirse abriendo la consola del navegador y ejecutando `ILSIS_validar(1109)`.

Tres decisiones conviene tenerlas presentes al leerlo. Los minutos suponen 4,8 km/h (80 metros por minuto), un supuesto de referencia y no una medición. Las rutas se dibujan uniendo los cruces de la malla con tramos rectos, de modo que las curvas aparecen simplificadas, aunque la longitud usada es la del tramo real. Y la dirección de la página guarda la etapa, el sector y, si lo hay, el punto de prueba (por ejemplo `index.html#inmediatez-4316` o `index.html#inmediatez-4316-p-7247-21279-6516`), de modo que un enlace abre directamente esa vista.

Para cambiar el diseño se edita `ilsis_v2/visor.html`, no la copia de `resultados/visor/`, que se sobrescribe en cada corrida.
