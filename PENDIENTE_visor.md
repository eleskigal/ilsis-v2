# Pendiente · visor «Ruta ILSIS V2» (anotado el 9 de diciembre de 2026)

## Pedido de Julián, textual

«Piensa en que cualquier persona que use la herramienta debe poder comprender, hazlo mas intuitivo, mejora la experiencia y recuerda que hace el indice, eso debe quedar re claro».

## Dónde quedó

La versión publicada es la del artefacto https://claude.ai/artifact/VMAHAQ1J336rEBQoM1LXEU (slug `e59079de-b0ad-4bef-be71-e563053fc7bd`, versión `1796861825-d6f7`, privada, con el permiso `downloads` declarado). Se edita `ilsis_v2/visor.html` y se copia a `resultados/visor/index.html`; luego se republica solo `index.html` con `publish_files`, que conserva `datos.js` y `red.js`. La vista previa local es la configuración «visor-ilsis» de `.claude/launch.json` (puerto 8765).

Ya funciona así: un mapa con buscador, modo «Elegir sector / Probar un punto», zoom y leyenda, y un panel con tres pestañas (Sector, Ranking y Comparar), con descarga en CSV. Las 29 pruebas pasan (`python -m unittest pruebas.test_ilsis_v2`). Falta comprobar la descarga del CSV dentro del artefacto publicado.

## Avance del 9 de diciembre (versión 1796862736-f9b3)

Ya están hechos los pasos 1 a 4:
- la bienvenida con el glosario y el botón «¿Qué es esto?»;
- el puntaje leído en una frase;
- la explicación de cada componente en palabras sencillas;
- la leyenda «Más oscuro = mejor»;
- el vidrio, las sombras y los degradados.

Falta el paso 5: probar con alguien que no conozca el índice, así como la descarga del CSV dentro del artefacto.

## Qué hacer al retomar

1. **Explicar qué es el índice desde la entrada.** Una pantalla o tarjeta de bienvenida en lenguaje llano:
   - qué es el ILSIS: ordena los 1.109 sectores catastrales de Bogotá según qué tan favorables son para que se ubique un hogar víctima según su etapa en la ruta de atención;
   - qué son las tres etapas (inmediatez, emergencia e integración local);
   - que el V2 mide la cercanía caminando por las calles y no en línea recta;
   - cómo se lee el puntaje (de 0 a 100, más es mejor) y qué significa el decil 1.

   Debe poder cerrarse y volver a abrirse con un botón «¿Qué es esto?».
2. **Guiar el primer uso.** Mostrar tres pasos cortos (busque o toque un sector, mire por qué tiene ese puntaje, compare o pruebe otro lugar) y quitar la jerga en la interfaz:
   - explicar «eficiencia», «equidad» y «seguridad» con una frase cada uno, por ejemplo con una ayuda emergente;
   - explicar «percentil de corte» y «decil» en palabras simples.
3. **Escribir el puntaje como respuesta.** Una frase automática del tipo «Este sector está entre el 30% mejor de Bogotá para inmediatez; lo que más le resta es la distancia a X».
4. **Dejar claras las acciones principales.** Revisar los nombres de los botones, los estados vacíos, la leyenda (que diga «más oscuro = mejor lugar») y el aviso del punto de prueba; en el teléfono, que la leyenda no tape el mapa.
5. **Probar, publicar y documentar.**
   - Probar con una persona que no conozca el índice, o al menos revisar la página contra la sección 14 del manual y la lista de experiencia de uso (m7).
   - Probar en computador y teléfono.
   - Republicar el artefacto, actualizar la sección 12 del LEEME y correr las pruebas.

## Dirección visual que pidió Julián

Julián compartió dos referentes y dijo «En diseño me gusta este». Están guardados en `referencias_diseno/`: `referente_fleetx.webp`, un tablero de logística, y `referente_overview.png`, un resumen de flujos de trabajo. De ellos se toma lo siguiente.

- **Lienzo y tarjetas:** fondo gris muy claro (cercano a #F1F1F1) y tarjetas blancas con esquinas amplias (16–24 px). Mucho aire entre bloques; cada bloque lleva un icono y un título corto en el encabezado.
- **Navegación lateral:** un riel estrecho de iconos a la izquierda, con el activo en una pastilla de color. Servirá para Mapa, Ranking, Comparar y «¿Qué es esto?».
- **Indicadores:** una cifra grande y delgada como protagonista (el «340» del segundo referente), con la comparación en una pastilla pequeña debajo. Al lado, mosaicos pequeños de indicadores (salud 92%, temperatura 22 °C), que aquí serían el puntaje, el puesto, el decil y los minutos al servicio clave.
- **Botones:** en forma de pastilla. El principal va en tinta oscura con texto blanco y los secundarios con borde fino.
- **Listas:** etiquetas de estado en pastilla, como «Active» o «Delayed», que aquí servirían para el decil o para indicar si un sector está dentro del filtro.
- **Gráficos y cola de acciones:** gráfico de puntos tipo matriz para distribuciones. La cola «Needs you» del segundo referente sirve de modelo para «Qué revisar» o los candidatos en comparación.
- **Color:** un solo color de acento sobre una base gris. En nuestro caso el acento es el rojo Bogotá #E4032E, reservado al dato clave y al elemento activo; nada de naranja ni de una paleta nueva.
- **Excepción autorizada por Julián para este visor:** sí van sombras, vidrio y degradados («jugemos con esto también»; mensaje del 9 de diciembre de 2026).
  - Sombras suaves y difusas en las tarjetas y en los controles flotantes, de baja opacidad y sin bordes duros.
  - Vidrio (`backdrop-filter: blur`, con fondo blanco semitransparente) en los paneles que flotan sobre el mapa: buscador, leyenda, zoom y tarjeta del sector en el teléfono. Debe tener respaldo opaco donde el navegador no lo soporte.
  - Degradados sutiles en el lienzo y en los acentos, sin sacrificar contraste: el texto sobre vidrio debe cumplir AA. Nunca degradado en la escala de deciles, que sigue siendo por pasos.
  - Esta excepción vale solo para este visor y no cambia el manual. Si Julián quiere volverla regla, se edita primero el manual.
- **Lo que no cambia:** las tipografías siguen siendo Montserrat, Playfair Display y Oswald. En piezas de víctimas, nada de rojo dramático: el rojo aparece en poca superficie.

## Prioridad absoluta: que cualquier persona entienda

Julián lo dijo así: «Lo mas importante cualquier persona debe tener la capacidad de comprender». El diseño está al servicio de eso. Prueba de aceptación: alguien que nunca oyó del ILSIS abre el visor y en menos de un minuto puede decir:

- qué mide el índice;
- si un sector es bueno o malo y por qué;
- cómo cambiaría el puntaje si el servicio estuviera en otro lugar.

Criterios para cumplirlo:

- **Lenguaje de vecino, no de técnico.** Los términos técnicos (percentil, normalización, componente) van solo en ayudas desplegables.
- **Frases antes que números.** Cada cifra se acompaña de su lectura («59,8 de 100: mejor que 3 de cada 4 sectores»).
- **El color dice qué es bueno.** La leyenda lo nombra en palabras: «más oscuro = mejor lugar para que se ubique el hogar».
- **Primera vista con un solo mensaje y una sola acción sugerida.** El resto se descubre después.

No se cambia la lógica de las rutas ni del puntaje (validada contra el índice: diferencia mediana de 0,3 m en las distancias; en el puntaje, hasta 0,006 puntos en el 95% de los casos y 1,5 como máximo).

## Avance del 10 de diciembre

Julián pidió «aun mas intuitivo», jugar con espacios y retículas, letra más delgada (no negrilla) y fondo blanco hueso. Se hizo lo siguiente:
- **Fondo y tarjetas:** fondo blanco hueso (#F7F3EB a #EFE9DE) y tarjetas #FFFDF8.
- **Letra:** Montserrat en 300 y 400 para las cifras y los títulos, y 500 o 600 solo en el énfasis.
- **Retícula:** de 8 px, con más aire entre bloques.
- **Tarjeta de puntaje:** abre con un veredicto en palabras («Buen lugar para inmediatez») y la cifra grande y delgada; debajo, una frase y tres mosaicos (puesto en Bogotá, grupo o decil, y lo que más le resta).
- **Botón de ayuda:** «¿Qué es esto?» quedó junto al título.

Queda pendiente probar con una persona que no conozca el índice y descargar el CSV desde el artefacto.

Más tarde, el mismo día, se hizo lo siguiente:
- **Fondo:** casi blanco (#FCFBF8 a #F7F5F0) y tarjetas #FFFEFC.
- **Vidrio:** en las pestañas, en los botones y en el panel lateral.
- **Fórmula:** se quitaron las líneas de color sobre los porcentajes de la fórmula, que Julián no quería, y se cambiaron por un punto pequeño.
- **Vista de barras:** el interruptor «Mapa / Top 20 en barras» sobre el mapa muestra los 20 sectores con mayor puntaje según los filtros del ranking, cada barra partida por componente y con el puesto en Bogotá. Al tocar una barra se abre el sector sin salir de las barras.
- **Corrección:** «supera a X de cada 100» ya no redondea hacia arriba; el tope es 99.

En la revisión de UX se hizo lo siguiente:
- **Botones oscuros:** pasaron a vidrio translúcido, que Julián pidió.
- **Título:** queda en una sola pregunta, porque la etapa ya se ve en los botones.
- **Interruptor Mapa / Barras:** baja a la esquina inferior derecha para no chocar con el buscador.
- **Probar otro lugar:** el botón desactivado explica que espera a que carguen las calles.
- **Teléfono:**
  - una tarjeta flotante sobre el mapa muestra el sector, el puntaje y el veredicto, con «Ver detalle», que baja al panel, y «Colores», que abre la leyenda;
  - la leyenda queda oculta hasta pedirla, porque antes tapaba medio mapa y el resultado quedaba fuera de la pantalla.

También se pasó a vidrio casi transparente el panel de resultados, con todo el desarrollo del índice:
- **Escritorio:** el panel flota sobre el mapa, así que el mapa se ve a través de él con desenfoque fuerte.
- **Elementos del panel:** las pestañas, la tarjeta de puntaje, los mosaicos y los recuadros también son translúcidos.
- **Zoom y encuadre:** el zoom, el botón ◎ y la vista inicial se centran en la parte del mapa que queda libre a la izquierda del panel.
- **Teléfono:** el panel sigue debajo del mapa.

El mapa ahora tiene un control de capas (botón de capas junto al zoom) con seis capas que se pueden apagar: colores del puntaje, localidades, nombres de avenidas, calles, vías principales y puntos del servicio elegido. La elección se guarda en el navegador.

Para no saturar el mapa, los nombres se muestran así:
- **Localidades:** sus nombres aparecen con la ciudad completa y se ocultan al acercarse mucho.
- **Avenidas:** sus nombres (las 45 más largas de la Malla Vial Integral, campo MVINOMBRE) aparecen solo al acercarse, con un tope por nivel de zoom y sin chocar entre sí, con el sector elegido ni con el panel.
- **Origen de las etiquetas:** `visor.etiquetas()` en visor.py las genera; el datos.js publicado se completó con ellas sin recalcular el índice.

## Pasada para alguien que nunca lo ha visto (10 dic)

**Nombres llanos.** Los componentes se muestran como «Buena conexión» (eficiencia), «Servicios cerca» (equidad en inmediatez y emergencia), «Donde vive quien lo necesita» (equidad en integración local) y «Seguridad». El término técnico queda entre paréntesis en el glosario.

**Momento de la atención.** El selector se llama «Momento de la atención» y debajo explica en una frase cada etapa. Esas frases son una síntesis propia de las etapas de atención; **falta validarlas con la Consejería**.

**Ayuda de arriendo (inmediatez).** Un bloque muestra:
- el arriendo promedio estimado del sector en 2026, redondeado a miles;
- las cuatro ayudas (A $388.000, B $553.000, C $721.000, D $941.000), con ✓ o ✕ según alcance o no.

El libro no dice qué distingue cada tipología: **pendiente de preguntar a la Consejería**.

**PIMI.** En integración local se explica en una frase qué es.

**Glosario.** Suma tres entradas: momento de la atención, ayudas de arriendo y PIMI.

**Cambios de texto:**
- «Grupo (decil)» pasó a «Grupo».
- «pesa / obtiene» pasó a «vale hasta / aquí saca».
- «ya no suma» pasó a «a más de X ya no da puntos».
- La leyenda dice «Puntaje total».
- El botón de barras dice «Top 20».

**Datos y código.** `insumos.tipologias()` y `visor.py` exportan `arriendo_2026` y `tipologias`; el datos.js publicado se completó sin recalcular el índice.

## Hoja metodológica, filtro por leyenda y modo noche (10 dic)

**«Cómo funciona» (`metodo.html`, enlazada desde el visor).** Es un relato por escenas: el mapa de Bogotá queda fijo y cambia a medida que se avanza, con los datos reales del visor. Los pasos son:
1. los 1.109 sectores;
2. medir caminando, con un esquema de línea recta contra calles y los arreglos de la malla;
3. minutos a pie al colegio público más cercano;
4. de minutos a puntos, con una barra que se puede mover y el límite del percentil 90;
5. eficiencia, equidad y seguridad, cada una con su mapa;
6. pesos por momento de la atención;
7. el ejemplo de Las Margaritas, donde 26,3 + 17,2 + 16,3 dan 59,8;
8. puesto y grupos;
9. qué cambia frente al V1, controles y límites.

Cifras de la hoja: las de LEEME §5, §9 y §10; las demás se calculan desde datos.js.

**Conceptos.** Se mantienen eficiencia, equidad y seguridad como nombres, con la explicación en lenguaje llano al lado, por indicación de Julián.

**Filtro por leyenda.** Los diez colores de la leyenda son botones que filtran por grupo. El filtro actúa sobre el mapa, Mejores y Top 20, y se borra con «ver todos».

**Modo día y noche.** Un botón en ambas páginas cambia el modo, y la elección se guarda en el navegador (`ilsis-v2-tema`).

**Nota técnica.** Se quitó del pie del visor la nota larga; su contenido está en el LEEME.

**Top 20 por componente.** El Top 20 en barras tiene un selector: Puntaje total, Eficiencia, Equidad y Seguridad. Comparte la elección con la leyenda del mapa. Al elegir un componente, ordena por su nota de 0 a 100 y muestra el puesto en ese componente. En seguridad hay varios sectores empatados en 100.

**Entrada por la guía.** Al entrar se ve primero «Cómo funciona» (`index.html`), que termina con las instrucciones de uso y el botón «Entrar al mapa». El mapa queda en `mapa.html`, ya no abre la bienvenida sola y el botón «Cómo funciona» vuelve a la guía. Los enlaces viejos con sector (`index.html#inmediatez-4316`) redirigen al mapa.

**Verificación independiente de los cálculos (10 de diciembre de 2026).** `pruebas/verificar_formulas_libros.py` lee las fórmulas de la hoja de cálculo de los tres libros ILSIS, las traduce a Python sin usar el paquete y las evalúa dos veces. Con los valores del V1 guardados en los libros reproduce el ILSIS de cada libro con diferencias de 10⁻¹⁶. Con las variables del V2 y los percentiles recalculados reproduce la eficiencia, la equidad y el ILSIS publicados en los 1.109 sectores de las tres etapas, sin ninguna diferencia de puesto ni de decil. También se cotejaron `datos.js` contra los parquet (puestos, deciles y ayudas de arriendo iguales; ILSIS redondeado a un decimal) y las cifras de la guía contra los datos. Hallazgos corregidos: el desglose del mapa recalculaba los componentes con distancias redondeadas al metro (diferencia máxima de 0,011 puntos), y ahora usa los componentes oficiales; la guía decía 46 puntos a 10 minutos en el texto inicial (el valor es 44) y «la red final tiene 136.957 tramos» (son los tramos de partida). La verificación no recalcula las distancias caminando; esas las cubren los controles de la corrida (caminando ≥ línea recta, distancias finitas).

**Guía: la receta completa (paso 7).** Muestra, por momento, los puntos que puede aportar cada componente y cada variable, la regla con que cada variable se vuelve nota, las fórmulas exactas de los libros y el puntaje máximo que permite la fórmula (86,7 en inmediatez y emergencia por la regla de servicios; 97,6 en integración local). Al tocar una fila, el mapa muestra esa nota.

## Comentarios recibidos el 29 de diciembre de 2026 (Correcciones ILS.docx)

Aplicados en la guía y el mapa: «sector catastral» en vez de «pedazo»; la pregunta pasa a ser dónde conviene que se ubique un hogar víctima según su trayectoria en la ruta de atención, y no dónde abrir un servicio; se retira la nota de los 23 sectores (sigue explicada en el LEEME); «distorsionan» en vez de «aplastan»; plazos de las etapas (inmediatez hasta tres meses después del hecho, emergencia desde la inclusión en el RUV y hasta un año después, integración local después de ese año); y botón «Seguridad» desactivado en integración local, donde la seguridad pesa dentro de la eficiencia (7,5 de 100 puntos). El cálculo no cambió.

Después, por pedido de Julián, las tres etapas se definieron como lo hace la norma (Ley 1448 de 2011, artículos 63, 64 y 66A, este último adicionado por la Ley 2421 de 2024; Decreto 1084 de 2015, artículo 2.2.6.5.2.4), en reemplazo de los plazos del comentario. La inmediatez va de la declaración a la inscripción en el RUV y los tres meses son el plazo entre el hecho y la solicitud; el año de la emergencia se cuenta entre el desplazamiento y la solicitud, no desde la inclusión. La norma tiene además la atención humanitaria de transición (artículo 65), que el índice no mide.
