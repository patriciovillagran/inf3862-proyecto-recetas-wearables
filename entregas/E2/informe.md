<div class="portada">
<p class="curso">INF3862 Plataformas Big Data para Data Science · Magíster en Inteligencia Artificial, PUC</p>
<h1>Entrega 2: Ingesta y procesamiento</h1>
<p class="subtitulo">Balance energético diario a partir de recetas y relojes inteligentes</p>
<p class="autor">Patricio Villagrán · Noviembre de 2026 · Repositorio: github.com/patriciovillagran/inf3862-proyecto-recetas-wearables</p>
</div>

## 1. Alcance

Esta entrega implementa el pipeline diseñado en la E1 para el tablero de balance energético diario. El notebook `entregas/E2/src/pipeline_e2.ipynb` carga los datos crudos en bronze, aplica ocho reglas de calidad, escribe silver en Parquet particionado por fecha local, construye gold y ejecuta las consultas A1 a A3. Además mide formatos y poda de particiones, prueba la idempotencia y los registros atrasados, y calcula los coeficientes del análisis de escala. Usa DuckDB 1.4.4 en una sola máquina (D26). Los datos no se versionan: se descarga `datos_proyecto_INF3862.zip` desde Canvas y se descomprime en `datos/`, como indica `datos/README.md`. Luego, desde la raíz del repositorio, el notebook se ejecuta con `uv sync` y `uv run jupyter nbconvert --to notebook --execute --inplace entregas/E2/src/pipeline_e2.ipynb`, en 3 a 4 minutos. Las cifras de este informe provienen de esa ejecución y quedan en `entregas/E2/anexos/resultados_e2.json`. Los códigos D25 a D45 remiten a `decisiones.md`.

La muestra son los usuarios con `AuthorId % 3 = 2` (D32): 102 usuarios con 107 relojes (62 Pulso S y 45 FitBand 2), de las cuatro zonas horarias, con 2 cambios de reloj en que los vínculos se solaparon y con el lote real más atrasado (5 días). Las mediciones entran completas a bronze; silver y gold procesan la muestra durante todo el período entregado. Un día es completo si tiene comidas registradas, ninguna dudosa y al menos 15 horas con mediciones (D10). Con `E2_MUESTRA=todos`, el mismo notebook procesa los 300 usuarios y reproduce las cifras de la E1: 17.499 días-usuario, 15.194.533 mediciones únicas, 4.792 sesiones y 21.996 comidas. Los días completos son 10.747, frente a 10.848 en la E1: la diferencia son 101 días con 15 o más horas de datos cuya única comida dudosa usa una receta de 0 kcal, la regla nueva de la E2 (D38; `resultados_e2_todos.json`).

## 2. Diseño del pipeline

### 2.1 ETL o ELT

Se adopta ELT (D25). De los criterios vistos en la clase de ETL y orquestación, el que decide es la necesidad de reprocesar. Los dos modelos de reloj usan nombres y formatos de fecha distintos, el 2,2 % de las mediciones de los 300 usuarios llega repetido y los atrasos alcanzan 107,7 horas: si una regla cambia, por ejemplo la de kcal anómalas o la de recetas en 0 kcal, se vuelve a procesar desde el crudo sin pedir los datos otra vez. El destino es un Lakehouse sobre almacenamiento de objetos, donde guardar el crudo es barato (115,5 MB por 61 días hoy, y 1,94 GB diarios con todos los usuarios de Food.com). Respecto de la privacidad, los datos no traen información que deba anonimizarse antes de guardarse, pero `AuthorId` identifica a usuarios reales de Food.com: los 300 usuarios con reloj aparecen con su nombre en las reseñas, y 213 también como autores de recetas. Por eso silver descarta `AuthorName` y el identificador del autor de cada receta, el pipeline no lee los nombres de las reseñas y bronze queda con acceso restringido. Un ETL solo convendría si el destino no pudiera guardar el crudo o si hubiera que anonimizar antes de escribir.

### 2.2 Capas

| Capa | Contenido | Formato y organización | Consumidor |
|---|---|---|---|
| Bronze | Archivos tal como llegan: mediciones por hora de recepción; sesiones recibidas por la sincronización hasta cada corte; copias horarias de `usuario`, `vinculacion` y `comida`; el catálogo por fecha de carga (D27). | JSONL comprimido, CSV y Parquet; `mediciones/fecha_recepcion=AAAA-MM-DD/HH.jsonl.gz`, `sesiones/corte=.../`, `operacional/corte=.../`, `catalogo/fecha_carga=.../`. Esquema al leer. | Solo el pipeline; sirve para reprocesar. |
| Silver | Mediciones con esquema único, sin repetidos, con dueño y hora local y con las marcas `fc_valida` y `kcal_anomala`; un agregado por usuario y hora; sesiones, comidas (kcal y marca `dudosa`), vínculos con vigencia efectiva, usuarios y recetas; cuarentena. | Parquet con zstd. Mediciones particionadas por `fecha_local` (60 archivos, 23,4 MB); horas y comidas por mes; tablas pequeñas en un archivo. | Gold; analistas que necesitan el detalle, entre corridas; la medición de la sección 4. |
| Gold | `fact_balance_diario` (usuario y día local), `fact_comida` y las dimensiones de usuario (tipo 2), fecha, receta y actividad (D36, D37). | Parquet con zstd; hechos particionados por mes. Cada corrida escribe una versión completa y la publica con un puntero `_actual.json`; se conservan las 3 últimas (D28). | Tablero (A1), equipo de producto (A2, A3), `resumen_dia` de la app y, en la E3, el dataset de ML. |

La carpeta `control/` registra los archivos ya procesados, la última versión publicada y las fechas de sesiones pendientes. La figura 2 (anexo B) muestra el flujo completo.

### 2.3 Orquestación

El DAG horario corre en el minuto 10 de cada hora UTC, cuando ya cerró el archivo de la hora anterior. Tiene 14 tareas con una responsabilidad cada una, que se nombran H1 a H14 para no confundirlas con las consultas T1 a T3 de la E1: H1 detecta los archivos nuevos, H2 copia el estado de la base operacional y las sesiones recibidas, H3 a H7 escriben silver, H8 valida silver, H9 y H10 escriben una versión nueva de gold, H11 la valida, H12 la publica, H13 actualiza `resumen_dia`, la tabla que lee la consulta F de la E1, y H14 confirma los archivos procesados. Un DAG diario, a las 00:30 UTC, copia el catálogo a bronze (C1) y lo valida en silver (C2); la corrida horaria usa la última versión validada. La figura 1 (anexo A) muestra las dependencias. El notebook declara el DAG como una lista de tareas con sus dependencias y un ejecutor que las corre en orden, en un solo proceso: H3 a H13 se pasan tablas temporales de una misma conexión de DuckDB, de modo que en Airflow correrían como una sola tarea, o cada una tendría que leer sus entradas desde silver o `control/`.

### 2.4 Reintentos, idempotencia y registros atrasados

Reintentos. Ante fallas de entrada y salida la corrida se reintenta 2 veces, cada 5 minutos, con un máximo de 30 minutos. Una validación fallida (H8 o H11) no se reintenta, porque daría el mismo resultado: detiene la corrida antes de publicar. Las corridas no se superponen: el DAG admite una sola activa y no recupera horas perdidas, porque H1 ya toma todos los archivos pendientes. La reescritura lee, modifica y escribe sin bloqueo, así que dos corridas simultáneas podrían borrarse lotes entre sí (D29).

Idempotencia (D29). Ninguna escritura agrega filas a ciegas. H4 reescribe cada partición de fecha que toca el lote como la unión de lo existente y el lote, sin repetidos por (`device_id`, `ts_medicion`) y conservando la lectura recibida más tarde. Cada archivo se escribe en un temporal y luego se renombra, de modo que quien lo lee ve el archivo anterior o el nuevo completo; en almacenamiento de objetos cumple ese papel la escritura de cada objeto, que también es atómica. Durante una corrida, silver puede tener algunas particiones ya reescritas y otras no. Por eso el tablero, la app y el equipo de producto leen gold, que se escribe en una carpeta de versión nueva y solo H12 publica, cambiando el puntero con un renombre. H14 confirma los archivos procesados al final: si la corrida falla antes, la siguiente vuelve a procesar el mismo lote, y como cada escritura reemplaza, el resultado es el mismo. Las fechas de sesiones que cambiaron se guardan en `control/` antes de reescribir silver y se borran al confirmar, para que un reintento no las pierda. Esto aplica lo visto en clase: repetir la misma carga produce el mismo estado final, el tablero lee una versión validada y el avance se confirma después de persistir.

Registros atrasados (D30). Una medición atrasada cae en la partición de su fecha local de medición, que se reescribe aunque sea antigua. Gold se recalcula desde la fecha más antigua que cambió en silver hasta la fecha del corte, con un mínimo que cubre el día local en curso y los 5 anteriores. Como el corte se expresa en UTC y los relojes están entre UTC−5 y UTC−8, ese mínimo son la fecha UTC del corte y las 6 anteriores. El día en curso cambia cada hora porque avanzan las horas transcurridas, y la ventana mínima también recoge las comidas registradas o borradas en esos días. La E1 proponía una ventana fija, que alcanza para los datos entregados (el máximo atraso es de 5 días locales), pero no para un lote más antiguo. Además, la tasa de reposo del día d usa solo los 28 días que terminan en d (D34): un día ya calculado no cambia porque lleguen días posteriores.

Base operacional (D31). Una extracción por fecha de creación no detecta desvinculaciones ni borrados. Por eso `usuario` (300 filas) y `vinculacion` (315 filas) se copian completas cada hora, y `comida` se extrae para la ventana mínima de recálculo más un día de margen: si una comida reciente se borra, desaparece de silver en la corrida siguiente. Los vínculos se cierran en la fecha del vínculo siguiente del mismo usuario, como anticipó D14.

## 3. Implementación

La carga completa de la muestra procesa los 1.449 archivos en 18,1 segundos; H4, que lee 15,5 millones de filas JSON y escribe silver, toma 13,8 segundos. La tabla siguiente resume cada capa.

| Tabla | Filas | Tamaño |
|---|---|---|
| Bronze: mediciones crudas (300 usuarios, 1.449 archivos) | 15.540.132 | 115,5 MB |
| Silver: mediciones de la muestra (60 particiones por fecha local) | 4.991.935 | 23,4 MB |
| Silver: horas por usuario, sesiones, comidas | 117.598 · 1.697 · 7.249 | 1,4 MB |
| Silver: recetas (sin datos del autor) | 522.517 | 9,3 MB |
| Gold: `fact_balance_diario` · `fact_comida` | 5.947 · 7.249 | 0,35 MB |
| Gold: `dim_usuario` (versiones contiguas) · `dim_receta` (con la fila de receta inexistente) | 209 · 522.518 | 9,3 MB |

De los 5.947 días-usuario, 3.656 son completos y 352 no tienen mediciones (gasto nulo, D35). La estimación de las horas sin datos aporta el 10,2 % del gasto; la mediana de la tasa de reposo es 64,6 kcal por hora y solo 2 días con mediciones usan la tasa de respaldo de 66 kcal por hora, la nocturna poblacional de la E1. En los días completos, la mediana del balance es de −541 kcal (p10 de −1.618 y p90 de 2.336), cercana a los −544 kcal de la E1 con todos los usuarios. La media es de +6,5 kcal: unos pocos días con mucho consumo registrado alargan la cola positiva, por eso las medias de A2 quedan sobre la mediana.

### 3.1 Reglas de calidad y su efecto

| Regla | Acción | Registros | Efecto en el resultado |
|---|---|---|---|
| R1. Los dos formatos de reloj (`device_id` y `dev`, fecha ISO y epoch en ms) | Corregir | 762.044 | Las filas de FitBand 2 pasan al esquema común; 0 ilegibles a cuarentena y 0 con formato distinto al modelo del reloj. Sin R1, el 15 % de las lecturas no se podría leer. |
| R2. Medición repetida por (`device_id`, `ts_medicion`) | Descartar; queda la última recibida | 115.681 (2,3 % de la muestra) | Evita sumar hasta 230.408 kcal dos veces, el 2,4 % del gasto medido, en 4.698 días-usuario; una parte cae dentro de sesiones, donde el gasto usa las kcal de la sesión. |
| R3. Frecuencia cardíaca nula o fuera de 30 a 220 | Marcar `fc_valida` | 115.747 nulas (2,3 %) y 2 bajo 30 | Solo cambia `fc_promedio`; las kcal y pasos de esas lecturas se conservan (D40). |
| R4. Más de 20 kcal por minuto del intervalo nominal (1 minuto en Pulso S, 5 en FitBand 2), o kcal negativas | Marcar y excluir del gasto | 4 | Las 4 están fuera de sesión y restan 89 kcal en 4 días; la mayor llega a 23 kcal en un minuto (D39). |
| R5. Sesión repetida (copia exacta del `session_id`) | Descartar | 23 | Evita contar dos veces 7.202 kcal de sesiones. |
| R6. Comida igual del mismo usuario menos de 1 minuto después | Descartar la copia | 48 | Evita sumar 46.717 kcal de consumo dos veces. |
| R7. Receta inexistente, porciones inválidas, o kcal por porción en 0 o sobre 3.000 | Marcar `dudosa`: no suma consumo y el día queda incompleto | 258 (17, 0, 38 y 203) | 223 días con 15 o más horas de datos quedan incompletos; 33 de ellos solo por recetas en 0 kcal, la regla nueva de la E2 (D38). |
| R8. Vínculos solapados de un usuario | Corregir la vigencia | 2 vínculos | Las mediciones del reloj anterior después del vínculo nuevo irían a cuarentena; en la muestra el reloj anterior no envió datos durante el solape, así que no hubo lecturas afectadas. |

R3 y R4 se cuentan en silver, después de quitar repetidos. Las reglas se aplican en H3 a H6. H4 verifica que cada medición válida tenga su desfase horario; H5 y H6, que ninguna sesión con vínculo vigente ni comida de un usuario conocido se pierda al cruzar con los desfases; y H8, que las claves sigan siendo únicas en lo escrito. Las sesiones sin vínculo vigente y las comidas sin usuario conocido se cuentan; en la muestra no hubo ninguna.

### 3.2 Consultas A1 a A3

Las consultas corren sobre vistas de la versión publicada de gold. A2 solo agrega un orden de salida. A1 usa parámetros de DuckDB, filtra usuario y meses antes del cruce para podar particiones y define la ventana móvil por rango de fechas (D44). A3 reemplaza `kcal_porcion <= 3000` por `NOT dudosa` (D38) y agrega un desempate por categoría. A1 entrega 30 fechas del usuario con más días completos, 25 de ellas completas, con su promedio móvil de 7 días. A3 encuentra 163 comidas en 56 categorías dentro de las 3 horas posteriores a una sesión intensa; las primeras son One Dish Meal (14 comidas; 32,6 g de proteína por porción), Dessert (13; 5,8 g) y Chicken Breast (9; 38,2 g). A2 muestra que el balance baja con la intensidad de la actividad del día:

| Intensidad | Días completos | Consumo medio | Gasto medio | Balance medio |
|---|---|---|---|---|
| Sin actividad | 2.567 | 1.854 kcal | 1.775 kcal | +79 kcal |
| Moderada | 608 | 1.945 kcal | 2.018 kcal | −72 kcal |
| Alta | 481 | 2.035 kcal | 2.317 kcal | −282 kcal |

### 3.3 Pruebas de idempotencia, fallas y atrasos

El notebook construye dos Lakehouse de prueba. El primero recibe todo en una corrida. El segundo hace una carga inicial al 7 de febrero, 7 corridas diarias y 14 horarias. En la corrida del 10 de febrero se simula una falla en H11, después de escribir silver y antes de publicar, y la corrida se repite. Después de la última, el mismo corte se ejecuta otra vez con un lote sintético de 31 mediciones: una copia del lote real más atrasado, desplazada para recibirse el 14 de febrero, con 29 lecturas del 7 de febrero (7 días de atraso) y 2 del 8, pasada la medianoche. Los resultados son los siguientes:

- La corrida fallida no cambió el puntero de gold ni la marca de archivos. Al repetirla, sus 84.267 mediciones se reconocieron como ya presentes y no se duplicaron.
- Al final, los dos Lakehouse coinciden fila por fila en silver (mediciones, horas, sesiones y comidas) y en gold (`dim_usuario` y ambos hechos), con 0 filas faltantes o distintas. Lo mismo ocurre con los 300 usuarios.
- Repetir la última corrida sin archivos nuevos publica una versión idéntica.
- El lote sintético cambió el gasto del 7 de febrero en +220 kcal. Ese día queda fuera de la ventana mínima (del 8 al 14 de febrero) y solo se recalcula por la regla de D30. El 8 cambió en +13 kcal. Por la tasa de reposo de 28 días (D34) también cambiaron el 9, 10, 12 y 13, en 1,2 kcal o menos, días con una hora sin datos: por eso el recálculo sigue hasta el corte y no se limita a las fechas del lote.

Una corrida horaria de la muestra toma una mediana de 1,4 segundos.

### 3.4 Limitaciones de la implementación

- La base operacional se simula filtrando los CSV entregados según el corte de cada corrida. En producción, H2 leería la base con una transacción de solo lectura.
- Las sesiones llegan con la sincronización de los relojes (D23). El notebook simula su llegada copiando a `bronze/sesiones/` las 4.840 filas de `sesiones.jsonl` (con sus 48 copias) que terminaron antes del corte; en producción se leerían por hora de recepción, como las mediciones.
- Un día local se trata como de 24 horas; en el período no hay cambios de horario, pero el día del cambio tendría 23 o 25. La tabla de desfases y el calendario de gold cubren de 2007 a 2009: un dato fuera de ese rango detiene la corrida antes de publicar.
- El ejecutor del notebook reintenta sin esperar; en producción, el orquestador aplicaría la espera de 5 minutos y el máximo de 30.

## 4. Medición: formatos y poda de particiones

La consulta medida es una variante de A1 calculada desde silver: kcal medidas, pasos y horas con datos por día de un usuario en los 36 días que lee A1 (sus 30 fechas y los 6 previos que necesita el promedio móvil de la primera). Las tablas de hechos de gold pesan 0,35 MB y no mostrarían diferencias. Las cuatro variantes devuelven el mismo resultado; se informa la mediana de 5 corridas, después de una de calentamiento y con la caché de DuckDB desactivada (D41). Los bytes leídos de Parquet se calculan con los metadatos de cada archivo: las columnas que la consulta usa, en los grupos de filas que el filtro no descarta.

| Variante | Archivos leídos | MB en disco | MB leídos | Tiempo (mediana) |
|---|---|---|---|---|
| CSV (un archivo) | 1 | 699,2 | 699,2 | 656 ms |
| Parquet en un archivo, ordenado por fecha | 1 | 23,8 | 5,1 | 47 ms |
| Parquet particionado, filtro sobre `ts_local` (sin poda de carpetas) | 60 | 23,4 | 7,7 | 75 ms |
| Parquet particionado, filtro sobre `fecha_local` (con poda) | 36 | 23,4 | 5,4 | 52 ms |

Tres mecanismos explican la diferencia:

- Compresión. La misma tabla ocupa 699,2 MB en CSV (140 bytes por fila), 49,2 MB en Parquet sin comprimir, 40,8 MB con snappy y 23,8 MB con zstd (4,8 bytes por fila): 29 veces menos que el CSV. Parquet guarda cada columna con su tipo y la codifica (diccionario, longitud de corridas), y zstd comprime el resultado. Por ejemplo, `kcal_anomala`, casi siempre falsa, ocupa 2 KB, y `author_id`, ordenado, 34 KB.
- Formato columnar. La consulta usa 6 de las 14 columnas, que en el archivo único pesan 8,1 MB (el 34 %). El CSV no permite leer solo algunas columnas: hay que interpretar el texto de cada fila completa.
- Poda. Con el filtro sobre la columna de partición, DuckDB abre solo 36 de los 60 archivos. Con el filtro sobre `ts_local` debe abrir los 60 y usar las estadísticas mínimo y máximo de cada grupo de filas para descartarlos: lee 2,3 MB más, casi todos de la columna `ts_local` que exige el filtro, y tarda un 44 % más. El archivo único ordenado por fecha logra una poda parecida con esas estadísticas: de los 8,1 MB de sus 6 columnas lee 5,1.

A esta escala, los tiempos de Parquet se miden en decenas de milisegundos, porque el costo fijo de abrir archivos pesa tanto como la lectura y el sistema operativo mantiene los archivos en memoria. La consulta sobre Parquet con poda es 13 veces más rápida que sobre el CSV y lee 130 veces menos bytes. Con más usuarios crece el ahorro absoluto; la proporción de bytes que se evita leer crece cuando la historia se alarga y la ventana consultada se mantiene, porque la poda deja fuera más particiones. La partición por fecha local se justifica además por la escritura: un lote reescribe solo los días que toca.

## 5. Escala

Se supone que todos los usuarios de Food.com, la unión de los 57.178 autores de recetas y los 271.907 autores de reseñas (299.892 usuarios), usan un reloj con el comportamiento de la muestra (D42). El escenario ×100 se aplica sobre esa base. Los volúmenes salen de coeficientes medidos: 850 mediciones únicas por usuario y día con reloj vinculado, 7,4 bytes por medición cruda en bronze (JSON con gzip; las crudas son un 2,3 % más que las únicas, por las repetidas que descarta R2), 4,7 bytes por medición en silver y 58 bytes por usuario y día en gold.

| Escenario | Mediciones por día | Acumulado | Bronze | Silver | Gold |
|---|---|---|---|---|---|
| Hoy: 300 usuarios, 1 año | 0,26 millones | 93 millones | 0,7 GB | 0,4 GB | 0,01 GB |
| Food.com, 1 año | 255 millones | 93.000 millones | 708 GB | 436 GB | 6,4 GB |
| Food.com, 3 años | 255 millones | 279.100 millones | 2,1 TB | 1,3 TB | 19 GB |
| ×100, 1 año | 25.500 millones | 9,3 billones | 70,8 TB | 43,6 TB | 636 GB |
| ×100, 3 años | 25.500 millones | 27,9 billones | 212 TB | 131 TB | 1,9 TB |

Límites de una sola máquina. El equipo de desarrollo tiene 12 hilos, 31,7 GiB de memoria y 439 GB libres. El tiempo de una corrida horaria se modela con cuatro términos medidos: leer el lote (3,6 millones de filas por segundo), escribir (0,67 millones de filas por segundo al reescribir 13,9 millones de filas replicadas), recalcular el agregado horario (3,4 millones de filas por segundo, o 0,81 millones si hay que deduplicar al leer) y recalcular gold (0,15 ms por usuario con 10.000 usuarios replicados; es una cota inferior, porque omite sesiones, comidas y la escritura de la versión).

El costo del diseño implementado no crece en proporción a los usuarios. Una sola lectura atrasada obliga a reescribir la partición completa de su fecha para todos. En la muestra, un archivo horario toca en promedio 1,9 fechas; con los 300 usuarios, 2,4. El notebook estima cuántas fechas tocaría un archivo con más usuarios a partir de los eventos de sincronización con cada atraso: hay 37.770 eventos sin atraso, 4.731 con 1 día, 257 con 2, 34 con 3, 4 con 4 y 1 con 5. El modelo predice 2,2 fechas para la muestra y 2,5 para los 300 usuarios, algo sobre lo observado, de modo que es conservador. Con todos los usuarios de Food.com, casi cada hora traería lecturas de los últimos 6 días: 5,9 fechas por archivo y unos 5,4 días completos reescritos por hora. Por eso la tabla compara el diseño implementado con una alternativa que escribe cada lote como archivos nuevos, recalcula solo las horas de usuario que el lote toca (47 mediciones por usuario y archivo en promedio) y compacta cada día una vez (D45).

| Escenario | Lectura | Escritura | Recálculo por hora | Gold | Total en hora punta | Total en hora media |
|---|---|---|---|---|---|---|
| Food.com, reescribir particiones | 7 s | 37,1 min | 7,4 min | 46 s | 45,4 min | 41,5 min |
| Food.com, agregar y compactar | 7 s | 35 s | 26 s | 46 s | 1,9 min | 1,4 min |
| ×100, reescribir particiones | 10,7 min | 63,1 h | 12,5 h | 76 min | 77,1 h | 70,7 h |
| ×100, agregar y compactar | 10,7 min | 58 min | 43 min | 76 min | 3,1 h | 2,3 h |

Con el diseño implementado, una máquina procesa la corrida horaria dentro de los 30 minutos hasta unos 200 mil usuarios: menos que Food.com. Agregando los lotes, la corrida de Food.com baja a 1,9 minutos, más una compactación diaria de unos 7 minutos, y el límite sube a unos 4,8 millones de usuarios. Las velocidades varían hasta 2 veces entre ejecuciones en este equipo (la corrida con los 300 usuarios, más larga, midió velocidades de reescritura de 0,3 a 0,5 millones de filas por segundo, frente a 0,7 a 0,9 con la muestra), pero esa variación no cambia el orden de las conclusiones. Además del tiempo hay otros dos límites:

- Disco. Bronze y silver crecen 3,1 GB al día, de modo que el disco local se llena en unos 5 meses. Ambos deben vivir en almacenamiento de objetos, como ya propone la arquitectura.
- Memoria. Un día de mediciones de Food.com ocupa 33,0 GiB en la memoria de DuckDB, más que la memoria del equipo (31,7 GiB) y que el límite que DuckDB usa por omisión (25 GiB, el 80 %). Con el diseño implementado habría que reescribir esa partición por partes; agregando lotes, cada corrida trabaja sobre el lote y las horas que toca.

En el escenario ×100, una hora de datos tardaría 77 horas con el diseño implementado y 3,1 horas agregando los lotes, y la compactación diaria tomaría unas 11 horas: hay que distribuir el cómputo.

Spark. Las operaciones que redistribuirían datos entre nodos (shuffle) son:

- la deduplicación por reloj y momento de medición, una transformación amplia que reparte las filas según su clave;
- el agregado por usuario, fecha y hora, donde Spark suma parcialmente en cada partición antes de redistribuir, como el `partial_sum` de la Actividad 4;
- la tasa de reposo, que agrupa los 28 días de cada usuario;
- el cruce de mediciones con sesiones por reloj y rango de tiempo.

En cada momento un reloj pertenece a un solo usuario, de modo que deduplicar por (`author_id`, `device_id`, `ts_medicion`) equivale a hacerlo sin `author_id`. Si todas estas operaciones incluyen `author_id` en su clave, el agregado y la tasa pueden reutilizar un mismo reparto por `author_id`, porque Spark no repite el intercambio cuando los datos ya están repartidos por un subconjunto de las claves. Ese reparto no se conserva al escribir Parquet organizado por `fecha_local`: al leer silver de nuevo, Spark vuelve a redistribuir, salvo que la tabla se guarde agrupada por `author_id` (bucketing) en un formato de tablas que lo registre. Las dimensiones se cruzan por broadcast. `dim_receta` pesa 9,3 MB en Parquet, justo bajo el umbral automático de 10 MB: si crece, o si Spark mide su tamaño en memoria con la ejecución adaptativa, puede superarlo, así que conviene enviar solo las columnas que se usan o indicar el broadcast de forma explícita. Un archivo de silver de 128 a 256 MB tendría de 27 a 55 millones de filas; ese tamaño busca leer pocos archivos grandes y no fija cuánto procesa cada tarea. La Actividad 4 mostró que coordinar demasiadas tareas cuesta más que el cálculo cuando hay pocos datos: 2 millones de filas tardaron 0,16 segundos en 1 partición y 4,0 segundos en 256, mientras que con 20 millones, 4 particiones bajaron el tiempo de 1,25 a 0,52 segundos.

Criterios de la clase de Hadoop. En volumen, Food.com (0,7 a 2,1 TB de bronze) y aun ×100 (71 a 212 TB) caben en almacenamiento de objetos, que ya es distribuido; en HDFS, con 3 réplicas, ×100 a 3 años ocuparía más de 600 TB físicos. Lo que obliga a distribuir en ×100 es el cómputo. El tiempo de respuesta tolera una hora. El acceso es mayormente de lectura de archivos y escritura por lotes, con reescritura de los días recientes. El cálculo se divide por usuario: solo la tasa de reposo cruza días, y siempre dentro de un mismo usuario.

Conclusión: no todavía. Con todos los usuarios de Food.com basta una máquina con DuckDB, con dos condiciones: bronze y silver en almacenamiento de objetos, y lotes agregados como archivos nuevos con recálculo de las horas tocadas y compactación diaria (D45), porque la reescritura de particiones implementada en la E2 no alcanza a esa escala. El cambio a Spark se justifica en el escenario ×100, donde ni agregando los lotes una máquina procesa una hora de datos dentro de la hora.

## 6. Registro de decisiones

`decisiones.md` agrega una columna de identificador y 21 decisiones de la E2 (D25 a D45). Nueve cambian o complementan decisiones de la E1:

| Decisión de la E2 | Cambia o complementa | Qué cambia |
|---|---|---|
| D27 | D19 | El catálogo de recetas pasa por bronze. |
| D28 | D17 | Silver y gold se guardan en Parquet, no en Delta. |
| D30 | D22 | El recálculo parte de la fecha más antigua que cambió. |
| D31 | D23 | `usuario` y `vinculacion` se copian completas cada hora. |
| D34 | D07 | La tasa de reposo usa una ventana de 28 días. |
| D35 | D06 | Un día sin mediciones tiene gasto nulo en lugar de estimar sus 24 horas. |
| D36 | D13 | `dim_usuario` agrega una versión "sin reloj". |
| D37 | D13 | `uso_nocturno` pasa de `dim_usuario` a `fact_balance_diario`. |
| D38 | D04 | Las recetas con 0 kcal también son dudosas. |

<div class="horizontal" markdown="1">

## Anexo A. DAG del pipeline

![Figura 1. DAG del pipeline](anexos/figura_1_dag.png)

<p class="pie">Figura 1. DAG horario (H1 a H14, minuto 10 UTC) y DAG diario del catálogo (C1 y C2, 00:30 UTC). La línea discontinua o punteada marca la dependencia de la carga diaria.</p>

</div>

<div class="horizontal" markdown="1">

## Anexo B. Flujo de datos por capas

![Figura 2. Flujo de datos por capas](anexos/figura_2_capas.png)

<p class="pie">Figura 2. Flujo de datos desde las fuentes hasta el consumo, con el contenido y la organización de cada capa.</p>

</div>
