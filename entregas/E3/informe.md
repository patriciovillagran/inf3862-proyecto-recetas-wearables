<div class="portada">
<p class="curso">INF3862 Plataformas Big Data para Data Science · Magíster en Inteligencia Artificial, PUC</p>
<h1>Entrega 3: Datos para ML y arquitectura final</h1>
<p class="subtitulo">Balance energético diario a partir de recetas y relojes inteligentes</p>
<p class="autor">Patricio Villagrán · Diciembre de 2026 · Repositorio: github.com/patriciovillagran/inf3862-proyecto-recetas-wearables</p>
</div>

## 1. Objetivo y evolución

El proyecto construye un tablero de balance energético diario. Para cada usuario y día local, compara las calorías consumidas, según las recetas de Food.com que registra en la app, con las gastadas que mide su reloj. La decisión que apoya es ajustar las sugerencias de recetas al gasto real de cada persona. El usuario ve su balance de los últimos 30 días con un promedio móvil de 7 días (A1). El equipo de producto compara el balance por intensidad de la actividad (A2) y las recetas preparadas tras una sesión intensa (A3).

La E3 cumple lo que la E1 comprometió en D01: predecir el balance del día siguiente. Cada día a las 10:00 UTC (02:00 a 05:00 locales), un proceso batch estima para cada usuario el balance del día local que comienza, con lo recibido hasta ese momento. Así, la app puede ajustar las sugerencias antes de que el usuario planifique sus comidas. Es batch porque se necesita una vez al día, no en línea (clase 7, lámina 18).

El trabajo está en `entregas/E3/src/pipeline_e3.ipynb`. Es la evolución del notebook de la E2: se copió, en lugar de editarlo, para conservar sin cambios la versión evaluada en `entregas/E2/src/`. Conserva las secciones 0 a 6 de la E2 (configuración, bronze, silver, gold, carga completa, reglas de calidad y A1 a A3), con el mismo código salvo las rutas de salida, y agrega las secciones 7 a 10, descritas en la sección 4. La medición de formatos, las pruebas de idempotencia y el análisis de escala quedan en el notebook de la E2. Como en la E2, las cifras salen de la muestra de usuarios con `AuthorId % 3 = 2` (D32). Desde la raíz del repositorio, con los datos de Canvas ubicados según `datos/README.md`, se ejecuta con `uv sync` y `uv run jupyter nbconvert --to notebook --execute --inplace entregas/E3/src/pipeline_e3.ipynb`. Los códigos D01 a D55 remiten a `decisiones.md`. La tabla resume la evolución por tema.

| Tema | E1 | E2 | E3 |
|---|---|---|---|
| Almacenamiento y formato | Lakehouse sobre almacenamiento de objetos, con silver y gold propuestos en Delta. | Parquet con zstd; gold en carpetas de versión con el puntero `_actual.json` (D28). | Lo mismo en Amazon S3 con cifrado KMS; tabla de ML en `gold/ml/` con manifiesto; Delta e Iceberg, más adelante (D51). |
| Procesamiento | Una máquina basta para 300 usuarios. | ELT con DuckDB 1.4.4 en una máquina y ocho reglas de calidad. | El mismo SQL y ejecutor en tareas efímeras de ECS Fargate, con lotes agregados y compactación diaria para Food.com (D45); Spark solo con ×100. |
| Orquestación | Proceso batch horario y carga diaria del catálogo. | DAG H1 a H14 y C1 a C2 con un ejecutor propio; Airflow solo como destino. | EventBridge Scheduler y Step Functions, con reintentos y una corrida activa (D53), más un proceso diario de predicción. |
| Calidad | Problemas medidos y regla de día completo (D10). | Reglas R1 a R8 con su efecto, validación antes de publicar y pruebas de idempotencia. | Las variables usan solo lo recibido antes del corte; se agrega el monitoreo de los datos y del error del modelo. |
| Consumo | `resumen_dia` para la app (F) y consultas A1 a A3 sobre gold. | A1 a A3 ejecutadas sobre la versión publicada de gold. | La app lee `resumen_dia` y `prediccion_dia` en PostgreSQL; producto usa QuickSight sobre Athena con vistas agregadas. |
| ML | Solo se anuncia la predicción del día siguiente (D01). | La tasa de reposo de 28 días evita que gold use días futuros (D34). | Tabla de modelamiento al corte, separación temporal, Ridge frente a referencias triviales y MLflow en la nube. |
| Costo | Supuesto de unos 100 USD al mes (D02). | Volúmenes y tiempos modelados para Food.com y ×100. | Decenas de USD al mes hoy, cientos con Food.com y miles con ×100 (D54). |
| Privacidad | Las reseñas quedan fuera (D09). | Silver descarta los nombres y bronze tiene acceso restringido (D25). | Datos de salud, seudónimo del `AuthorId`, agregados para BI y bronze por 13 meses (D55). |

## 2. Datos y pipeline (síntesis de E1 y E2)

### 2.1 Diseño de datos (E1)

Los datos llegan por tres vías: transacciones de la app (vínculos de relojes y 22.106 comidas), lotes de sincronización de 315 relojes de 300 usuarios (15,5 millones de mediciones y 4.840 sesiones en 61 días; 116 MB en JSON comprimido) y una carga diaria del catálogo de Food.com (522.517 recetas; 179 MB en Parquet). El perfilamiento midió los problemas que guían el diseño: dos formatos de reloj con nombres y fechas distintos, 2,2 % de mediciones repetidas por reintentos, atrasos de recepción con mediana de 1,3 h y máximo de 107,7 h, 84 usuarios que nunca usan el reloj de noche, 7.622 recetas con más de 3.000 kcal por porción, 110 comidas registradas dos veces y 6 cambios de reloj con dos vínculos activos a la vez.

El consumo son las kcal por porción por las porciones registradas (D03). El gasto suma las kcal medidas fuera de las sesiones, las de cada sesión y las horas sin datos estimadas con la tasa de reposo del usuario, con un error mediano de 1,4 % (D06, D07). El día se corta según la zona del reloj (D08) y es completo si tiene comidas registradas, ninguna dudosa y al menos 15 horas con mediciones (D10).

En el nivel operacional, un modelo relacional atiende a la app: `usuario`, `dispositivo`, `vinculacion` (un reloj activo por usuario), `receta`, `comida` y `sesion`. La tabla `resumen_dia`, con acceso por clave, sirve la consulta de frontera F, el balance de hoy en menos de 100 ms. Las mediciones no entran a esta base (D16). En el nivel analítico, un esquema estrella tiene dos hechos: `fact_balance_diario`, con una fila por usuario y día local (17.499 filas), y `fact_comida`, con una fila por comida. Sus dimensiones son `dim_usuario` (tipo 2, una versión por reloj), `dim_fecha`, `dim_receta` y `dim_actividad`. Los diagramas entidad-relación y estrella están en `entregas/E1/anexos/`, y el DAG y el flujo por capas, en `entregas/E2/anexos/`.

Las consultas transaccionales son T1, que vincula un reloj y cierra el anterior en una transacción; T2, que registra una comida y suma su consumo a `resumen_dia`; y T3, que identifica al dueño de un reloj en el momento de una medición. Las analíticas son A1 a A3 (sección 1) y nunca tocan la base de la app.

### 2.2 Pipeline (E2)

La E2 implementó un ELT con DuckDB 1.4.4 en una máquina (D25, D26). Bronze guarda los archivos tal como llegan, por hora de recepción, para reprocesar cuando cambia una regla; el catálogo también pasa por bronze, por fecha de carga (D27). Silver unifica, deduplica y marca, en Parquet con zstd y con las mediciones particionadas por fecha local. Gold contiene los hechos y dimensiones de la E1: cada corrida escribe una versión completa, la publica con el puntero `_actual.json` y se conservan las 3 últimas (D28).

Un DAG horario, en el minuto 10 UTC, tiene 14 tareas: H1 detecta los archivos nuevos, H2 copia la base operacional, H3 a H7 escriben silver, H8 lo valida, H9 y H10 escriben gold, H11 lo valida, H12 lo publica, H13 actualiza `resumen_dia` y H14 confirma los archivos procesados. Un DAG diario, a las 00:30 UTC, copia (C1) y valida (C2) el catálogo. El notebook los declara como listas de tareas y los corre con un ejecutor propio.

La idempotencia descansa en reescribir cada partición como unión deduplicada, escribir en temporales que se renombran y confirmar los archivos solo después de publicar gold (D29; detalle en la sección 6.2). Por los atrasos, gold se recalcula desde la fecha más antigua que cambió en silver, con un mínimo del día en curso y los 5 anteriores (D30), y la tasa de reposo usa solo los 28 días que terminan en cada día (D34). Las pruebas lo confirmaron: una carga incremental con una falla simulada en H11 terminó igual, fila por fila, que la carga completa; repetir una corrida publicó una versión idéntica; y un lote sintético con 7 días de atraso cambió en +220 kcal el gasto de un día que una ventana fija no habría recalculado.

Las ocho reglas de calidad unifican los dos formatos de reloj (R1, 762.044 lecturas), descartan mediciones, sesiones y comidas repetidas (R2, R5 y R6; 115.681, 23 y 48), marcan la frecuencia cardíaca inválida (R3), las kcal anómalas (R4) y las comidas dudosas (R7, 258) y corrigen los vínculos solapados (R8). En la muestra (102 usuarios y 107 relojes), gold tiene 5.947 días-usuario, 3.656 de ellos completos, con un balance mediano de −541 kcal. Con los 300 usuarios, el mismo notebook reproduce los 17.499 días-usuario y las 15.194.533 mediciones únicas de la E1.

La medición usó una variante de A1 sobre silver. Con el CSV de 699,2 MB tarda 656 ms; con Parquet particionado con poda abre 36 de 60 archivos, lee 5,4 MB y tarda 52 ms. Es 13 veces más rápida y lee 130 veces menos bytes, por la compresión (con zstd la tabla ocupa 29 veces menos), el formato columnar y la poda de particiones.

El análisis de escala supone que los 299.892 usuarios de Food.com usan un reloj. En un año, bronze llegaría a 708 GB, silver a 436 GB y gold a 6,4 GB; con ×100, bronze y silver llegarían a 70,8 TB y 43,6 TB. Los tiempos se modelaron con coeficientes medidos en una máquina; no se midieron a esa escala. Con la reescritura implementada, la corrida horaria de Food.com tomaría de 45 a 90 minutos en hora punta, sobre el máximo de 30 (coeficientes de la muestra y de los 300 usuarios, en `resultados_e2.json` y `resultados_e2_todos.json`). Si los lotes se agregan como archivos nuevos y se compacta una vez al día (D45), la corrida baja a 1,9 a 2,6 minutos, la compactación toma de 6,5 a 14,4 minutos y el límite de una máquina sube a 3,4 a 4,8 millones de usuarios. Con ×100, una hora de datos tomaría unas 3,1 horas. La conclusión fue "no todavía": Food.com cabe en una máquina con bronze y silver en almacenamiento de objetos y con D45; Spark se justifica recién con ×100.

## 3. Dataset para el objetivo

Unidad de observación (D46). Una fila por usuario (`AuthorId`) y día local objetivo d+1. Las filas se agrupan por `AuthorId` y no por `usuario_key`, para no cortar la historia de un usuario al cambiar de reloj (D36).

Variable objetivo. `balance_kcal` del día d+1 en la versión final de gold, es decir, las kcal consumidas menos las gastadas con las reglas de la E1 y la E2 (D03, D06, D34, D38). Solo cuenta si d+1 es un día completo (D10): un día sin comidas, con una comida dudosa o con menos de 15 horas medidas no tiene una etiqueta observable y se excluye, sin imputarlo. La etiqueta es el balance registrado, no el ingerido: con 1,7 comidas registradas por día (E1) y un balance mediano de −541 kcal, parte de su variación refleja cuánto registra cada usuario. Además, solo 766 de los 1.224 días de prueba (63 %) terminan completos: el proceso predice todos, pero el error se mide en esos días, que dependen del mismo hábito de registro. Como diagnóstico se predice también el gasto de d+1, en los días con 15 o más horas con datos.

Momento de predicción. Las 10:00 UTC de d+1, entre las 02:00 y las 05:00 locales en las cuatro zonas. El día d ya cerró, pero todavía faltan sus lotes atrasados: con los 300 usuarios, el 6,3 % de las lecturas de un día llega después de las 10:00 UTC del día siguiente, frente al 8,4 % a las 08:00 (en Los Ángeles, 7,7 % y 11,9 %; D46).

| Variable | Origen y transformación | Ventana |
|---|---|---|
| `gasto_media_7d` | `fact_balance_diario` al corte: promedio de `kcal_gastadas` de d−6 a d, en días con 15 o más horas | 7 días |
| `consumo_media_7d` | `fact_balance_diario` al corte: promedio de `kcal_consumidas` de d−6 a d, en días con comidas y ninguna dudosa | 7 días |
| `pasos_media_7d` | `fact_balance_diario` al corte: promedio de `pasos` de d−6 a d, en días con mediciones | 7 días |
| `balance_media_hist`, `gasto_media_hist` | `fact_balance_diario` al corte: promedio del balance en los días completos y del gasto en los días con 15 o más horas, hasta d; el primero es la referencia trivial R1 | histórica |
| `dias_completos_hist` | `fact_balance_diario` al corte: días completos hasta d (arranque en frío) | histórica |
| `gasto_ayer`, `horas_ayer`, `balance_ayer` | `fact_balance_diario` al corte: gasto, horas con datos y balance (si el día está completo) del día d tal como se veían a las 10:00 UTC; `balance_ayer` solo alimenta la referencia R2 | 1 día |
| `fin_de_semana` | Calendario, el mismo de `dim_fecha`: d+1 es sábado o domingo; se conoce de antemano | no aplica |
| `modelo_reloj` | `dim_usuario` vigente al corte: Pulso S, FitBand 2 o sin reloj | no aplica |

Fuga de información. No están disponibles al predecir el consumo, el gasto, las comidas, `dia_completo` ni `uso_nocturno` de d+1, que se conocen al cierre de ese día, ni las lecturas de días anteriores que llegan después del corte. Por eso las variables no salen de gold final ni de silver filtrado por hora de recepción: silver guarda solo la última copia de cada lectura repetida (D20), y el filtro perdería lecturas que sí habían llegado. Salen de reconstruir gold en cada corte con el mismo ejecutor y el mismo DAG de la E2, en un Lakehouse aparte que parte vacío: 52 corridas, una por corte diario (D47). Cada corte verifica que silver no tenga lecturas recibidas después del corte y que ninguna variable use fechas posteriores a d. La reconstrucción mide la fuga que evita: en el 34,4 % de las 4.922 filas comparables, el gasto del día anterior visto al corte falta o difiere en más de 1 kcal de su valor final, con una diferencia absoluta media de 24,9 kcal en las 4.922 filas, y las horas con datos de ese día son 18,3 al corte y 21,0 al final. Por D34, un día ya calculado no cambia con datos posteriores. La imputación, el escalado y la exploración usan solo el entrenamiento. Quedan dos supuestos declarados: las comidas se registran en el momento, porque `comidas.csv` no trae una hora de registro distinta, y las sesiones se simulan por su hora de término (E2 §3.4). En producción, `comida` debe guardar su hora de registro para aplicar el mismo corte, y la madurez debe cubrir también la ventana de 8 días en que una comida aún puede cambiar (D31); es la primera consulta al dueño de los datos.

Separación temporal (D48). Una etiqueta de d+1 se usa solo 107,7 horas después del fin de ese día en la zona más tardía; ese plazo es el atraso máximo observado (D22). Esa regla fija la brecha: un modelo entrenado al empezar la prueba, el 28-01 a las 10:00 UTC, solo ve firmes las etiquetas hasta el 22-01. El notebook comprueba la regla con aserciones. Los mismos usuarios aparecen en todos los períodos, porque el uso real es predecir días futuros de usuarios conocidos, y la prueba se usa una sola vez.

| Partición | Días objetivo d+1 | Filas | Con etiqueta de balance |
|---|---|---|---|
| Entrenamiento | 24-12-2007 al 22-01-2008 | 3.060 | 1.825 |
| Brecha (no se usa) | 23-01 al 27-01 | 510 | 306 |
| Prueba | 28-01 al 08-02 | 1.224 | 766 |
| Seguimiento (etiquetas aún no firmes) | 09-02 al 13-02 | 510 | 306 |

Versión de los datos (D51). La tabla se guarda en Parquet en `gold/ml/tabla_modelamiento/`, con un seudónimo en lugar del `AuthorId`, y el notebook escribe `entregas/E3/anexos/manifiesto_e3.json`. El manifiesto registra las fuentes (la huella de los 1.454 archivos del curso: los 1.449 lotes de mediciones y otros 5 archivos de datos), el código y el entorno (commit de la E3, sha256 de `uv.lock` y versiones de Python, DuckDB y scikit-learn) y el dataset (cortes de variables y de etiquetas, este último el 14-02-2008 a las 14:00 UTC, parámetros, conteos por partición y huella del contenido). La huella usa las variables redondeadas a 3 decimales, porque las sumas en paralelo pueden variar en el último. Para reproducir el dataset en seis meses se vuelve al commit, se ejecuta `uv sync` con el mismo `uv.lock`, se verifica la huella de los datos fuente (los de Canvas o su copia en bronze, retenida 13 meses según D55) y se ejecuta el notebook: la huella de la tabla debe coincidir. Dos ejecuciones seguidas del notebook entregado produjeron la misma tabla, valor por valor, con la huella `f2695874`. En este equipo la tabla se regenera en cada ejecución; en la arquitectura final, el snapshot queda en S3 con versionado de objetos.

## 4. Tabla de modelamiento y modelo base

El notebook agrega cuatro secciones: la 7, dataset para ML, reconstruye gold en los 52 cortes y escribe la tabla de modelamiento en `gold/ml/` (5.304 filas y 20 columnas); la 8 hace la separación temporal y entrena el modelo base; la 9 escribe el manifiesto y las predicciones de prueba con sus columnas de trazabilidad; y la 10 guarda los resultados para el informe. Con la muestra tarda unos 5 minutos: la carga completa toma de 25 a 40 segundos y la reconstrucción de los 52 cortes, de 2,5 a 4 minutos.

El modelo base es una regresión Ridge con `alpha` = 1, fijado de antemano (D49): con variables escaladas y 1.825 filas regulariza poco y se comporta casi como una regresión lineal. Va dentro de un pipeline de scikit-learn que imputa con la mediana, agrega indicadores de nulos y escala, todo ajustado con el entrenamiento. Con 30 días de entrenamiento no se separó un período de validación, así que no se ajusta ningún hiperparámetro: el conjunto ampliado (todas las variables) se fijó como candidato antes de ver la prueba, y el básico (promedios históricos, días de historia y fin de semana) se informa como contraste (clase 5, lámina 19). Las referencias triviales son la media y la mediana del entrenamiento, el promedio histórico del usuario hasta d, que es la que propone el enunciado, y el valor del día anterior. Se incluye la mediana porque la métrica es el error absoluto medio (MAE), elegido porque el balance es asimétrico (D49), y la constante que minimiza el MAE es la mediana, no la media.

| Modelo, en la prueba | Balance: MAE | Balance: RMSE | Gasto: MAE | Gasto: RMSE |
|---|---|---|---|---|
| Media del entrenamiento | 1.338 | 1.851 | 252 | 321 |
| Mediana del entrenamiento | 1.240 | 1.908 | 252 | 327 |
| Promedio histórico del usuario | 1.354 | 1.890 | 143 | 200 |
| Día anterior | 1.601 | 2.340 | 196 | 271 |
| Ridge básico | 1.332 | 1.856 | 146 | 201 |
| Ridge ampliado | 1.338 | 1.862 | 145 | 200 |

Kcal por usuario y día; 766 filas de prueba de balance y 1.172 de gasto, de 102 usuarios.

En el balance, la referencia más simple gana: la mediana del entrenamiento logra el menor error, 1.240 kcal, unas 92 kcal menos que el mejor Ridge. Ridge minimiza el error cuadrático y apunta a la media, que la cola positiva del balance desplaza hacia arriba; un modelo futuro para el balance debe ajustarse con pérdida absoluta, por ejemplo una regresión de cuantil 0,5. Entre el Ridge ampliado y el promedio histórico del usuario no hay diferencia significativa: 16 kcal a favor del Ridge, con un intervalo de 95 % por remuestreo de usuarios de -42 a +11 kcal; por zona, el Ridge mejora al promedio histórico en Los Ángeles y Nueva York y empeora en Denver. En el entrenamiento, la correlación entre un día y el siguiente es de 0,06 en el balance y de 0,64 en el gasto: el consumo registrado varía mucho de un día a otro y domina el balance. En el gasto, el promedio histórico del usuario baja el error a 143 kcal, frente a 252 de la media del entrenamiento, y el Ridge ampliado queda 2,8 kcal por encima (intervalo de 1,2 a 4,5): con 30 días de entrenamiento, el promedio del usuario ya resume casi todo lo que aportan las demás variables.

Para la decisión del proyecto, ajustar las sugerencias al gasto de cada persona, la predicción útil hoy es la del gasto, cuyo error es menor que una porción mediana de receta (de 212 a 351 kcal, E1). Por eso `prediccion_dia` publica el promedio histórico del usuario como gasto esperado. Para el balance no se publica un modelo hasta que alguno supere a la referencia vigente, según la regla de la sección 6.4.

## 5. Arquitectura final

La E1 definió una arquitectura por capacidades (E1, anexo B) y la E2 la implementó en una máquina con DuckDB, con una conclusión para Spark: no todavía (E2 §5). Esta sección asigna a cada capa una plataforma en AWS. El criterio es lo más simple que cumpla, con pago por uso, cómputo que se apaga entre corridas y almacenamiento que persiste (clase 6, lámina 5). La figura 1 del anexo A muestra el diagrama por capas.

| Capa | Plataforma | Función y permiso |
|---|---|---|
| 1. Fuentes | App móvil sobre Amazon RDS for PostgreSQL; relojes Pulso S y FitBand 2; catálogo Food.com. | La RDS guarda el OLTP de la E1, `resumen_dia` y la nueva `prediccion_dia`; en ella escriben solo la app, H13 y el proceso de predicción. Los relojes envían lotes; el catálogo llega a diario. |
| 2. Ingesta | Servicio de sincronización en Amazon ECS Fargate; tareas H2 y C1. | El servicio agrupa los lotes por hora y escribe JSONL.gz en bronze. H2 lee la RDS en una transacción de solo lectura; C1 copia el catálogo a las 00:30 UTC. Solo escriben en `bronze/`. |
| 3. Almacenamiento | Amazon S3 con SSE-KMS; RDS PostgreSQL para lo que lee la app. | Bronze en JSONL.gz; silver y gold en Parquet zstd, con cuarentena y versiones de gold (D28); `gold/ml/` con la tabla de modelamiento y su manifiesto; artefactos de modelos. Un prefijo por capa, con su política. |
| 4. Procesamiento | DuckDB 1.4 en tareas efímeras de ECS Fargate. | Corre H1 a H14, C2 y la reconstrucción de gold al corte. Con Food.com aplica D45: agrega lotes y compacta una vez al día. Lee bronze; escribe silver, gold y `resumen_dia`. |
| 5. DS/ML | scikit-learn en la misma imagen; MLflow Tracking y Model Registry (base pequeña aparte de la RDS de la app; artefactos en S3). | Proceso batch diario con corte a las 10:00 UTC que escribe `prediccion_dia` y guarda las variables de cada usuario en `gold/ml/variables_al_corte/`; reentrenamiento si el error supera un umbral. Lee solo `gold/ml/`, seudonimizado. |
| 6. Consumo | La app lee PostgreSQL por clave; producto usa Amazon QuickSight sobre Amazon Athena. | La app consulta `resumen_dia` y `prediccion_dia`. El tablero de producto (A2 y A3) ve solo vistas agregadas de gold. |
| 7. Operación | Amazon EventBridge Scheduler y AWS Step Functions; Amazon CloudWatch; GitHub Actions; Terraform. | Corridas horaria, diaria y de predicción con las reglas de reintento de la E2 y una corrida activa con candado (D29). Alarmas en CloudWatch. Integración continua en GitHub Actions, que también revisa el plan de Terraform con que se crean buckets, roles, claves, tareas y programaciones. |
| 8. Gobierno | AWS IAM, AWS KMS, AWS CloudTrail y AWS Glue Data Catalog. | Roles por servicio y audiencia con permisos por prefijo de S3; seudónimo del `AuthorId` (D55; sección 6.5). Manifiestos y `decisiones.md` dan el linaje. |

### 5.1 Comparación de alternativas

a) Procesamiento (capa 4).

| Alternativa | Ventajas | Desventajas |
|---|---|---|
| DuckDB en ECS Fargate | Reutiliza el SQL y el ejecutor de la E2. Con D45, Food.com tomaría de 1,9 a 2,6 min por hora (modelado). Pago por segundo, sin clúster (D02). | Una máquina: un día de Food.com ocupa 33 GiB de memoria, así que la compactación usa tareas de 16 vCPU y 64 GiB, y el tope es de 3,4 a 4,8 millones de usuarios. Los tiempos se modelaron en un equipo de 12 hilos con disco local: en Fargate deben medirse de nuevo leyendo S3. |
| Databricks (Spark, Delta, Unity Catalog, MLflow administrado) | Reúne ETL, BI y ML (clase 6, lámina 39); permisos y linaje en Unity Catalog (lámina 20); escala a ×100 sin migrar. | Cobra DBU además del cómputo; obliga a reescribir el pipeline en Spark; con poco volumen, coordinar tareas cuesta más que calcular (clase 4, lámina 25). |

Elegida: DuckDB en ECS Fargate, porque el volumen cabe en una máquina hasta Food.com. Databricks entra en ×100.

b) Almacenamiento y versión (capa 3).

| Alternativa | Ventajas | Desventajas |
|---|---|---|
| Parquet con versiones, puntero y manifiesto | Probado: la carga incremental coincide fila por fila con la completa (E2 §3.3). Sin dependencias. El manifiesto guarda fecha de corte, huella de los datos fuente, commit, `uv.lock` y huella del contenido. | Cada versión copia gold completo. Con D45 habría que administrar a mano los archivos de cada tabla y la compactación. Sin time travel de silver. |
| Delta Lake en S3 | Log de transacciones y time travel; MERGE y OPTIMIZE cubren D29 y D45; abre la ruta a Databricks (D17). | DuckDB 1.4 no escribe Delta y requiere otra librería (D28). El time travel depende de la retención del log y de VACUUM. |

Elegida: Parquet con versiones y manifiesto, porque hay un solo escritor y la reproducción descansa en bronze, retenido 13 meses (D55), el corte y el manifiesto, y no en versiones que expiran.

c) Operación: orquestación (capa 7).

| Alternativa | Ventajas | Desventajas |
|---|---|---|
| Step Functions con EventBridge Scheduler | Sin servidor; menos de 1 USD al mes. Reintentos y tiempo máximo nativos. Se integra con ECS y CloudWatch. | Sin `max_active_runs`: requiere un candado propio. Definición en JSON, menos legible. Reprocesos a mano. |
| Amazon MWAA (Airflow administrado) | Es la referencia de la E2 (D29): `max_active_runs`, reprocesos por fecha e interfaz gráfica. | Entorno siempre encendido, con costo fijo del orden de cientos de USD al mes, más que todo D02. Hay que mantener Airflow. |

Elegida: Step Functions con EventBridge, porque cumple las políticas de la E2 sin costo fijo. El DAG sigue declarado en el código.

d) DS/ML (capa 5).

| Alternativa | Ventajas | Desventajas |
|---|---|---|
| MLflow Tracking y Model Registry | Lo usa el curso (clase 6, lámina 23; clase 7, lámina 43). Casi sin costo: una base pequeña y S3. Portable a Databricks. | Hay que operar su base y actualizarlo. Autenticación básica; interfaz a demanda. |
| Amazon SageMaker (Model Registry, Feature Store, endpoints) | Administrado e integrado con IAM. Trae almacén online y endpoints para inferencia en línea. | Cobra por instancias y almacén online; demasiadas piezas para un modelo pequeño que predice una vez al día. |

Elegida: MLflow, porque la predicción es batch para el día siguiente (clase 7, lámina 18) y basta registrar corridas, versiones y métricas.

### 5.2 Costo mensual

Orden de magnitud con precios de lista referenciales de AWS en us-east-1, sin descuentos por compromiso, y con los volúmenes y tiempos modelados en la E2 (§5).

| Escenario | Orden de magnitud | Principales partidas (USD al mes) |
|---|---|---|
| Hoy: 300 usuarios | Decenas: 70 a 100 | RDS de la app, unos 15; base de MLflow, unos 15; QuickSight (1 autor), unos 24; servicio de sincronización, 10 a 30; CloudWatch, KMS y CloudTrail, unos 10; Fargate, S3 (1,1 GB al año), Step Functions y Athena, menos de 5. |
| Todos los usuarios de Food.com (299.892) | Cientos: 300 a 600 | RDS de la app más grande, 110 a 250 según la alta disponibilidad; servicio de sincronización, 50 a 150; QuickSight, 50 a 80; Fargate (corrida horaria y compactación), 20 a 60; S3, unos 26 al cierre del primer año (1,15 TB); seguridad y monitoreo, 20 a 30. |
| ×100 | Miles | S3, unos 2.600 al cierre del primer año (115 TB); Spark para 3,1 h de cómputo por hora de datos, 3.000 a 4.000; base e ingesta escaladas. |

Lo que determina el costo:

- El almacenamiento acumulado y la retención de bronze por 13 meses (D55): con Food.com, bronze y silver crecen 3,1 GB al día.
- Los objetos que escribe la ingesta. Con Food.com, un objeto por sincronización costaría unos 400 USD al mes solo en PUT: 9 sincronizaciones por reloj al día (E1) por 299.892 usuarios. Por eso se agrupan por hora.
- El diseño de escritura (D45). Con la reescritura de la E2, la corrida de Food.com tomaría de 45 a 90 min en hora punta (modelado), sobre el tope de 30 min.
- Los servicios siempre encendidos: hoy pesan más la RDS y las licencias de BI que los datos.
- La red: las tareas efímeras usan IP pública sin puertos de entrada y leen S3 por el endpoint de gateway, sin costo; así se evita un NAT Gateway, de unos 33 USD al mes más el tráfico.

D02 suponía unos 100 USD al mes: vale para la escala actual, no para Food.com, que pasa a cientos de USD.

### 5.3 Qué no se incluye todavía

- Spark o Databricks: entra en ×100 o sobre 3,4 a 4,8 millones de usuarios, cuando una máquina no procesa una hora de datos dentro de la hora.
- Streaming e inferencia en línea: la predicción es para el día siguiente y el lote basta (clase 7, lámina 18). Entra si hay que ajustarla durante el día.
- Feature Store con almacén online: sirve para inferencia en milisegundos (clase 5, lámina 45); `gold/ml/variables_al_corte/` cumple el papel offline. Entra con la inferencia en línea.
- Delta Lake o Iceberg: con un escritor bastan versiones y manifiesto. Entran al implementar D45 en S3 o con varios escritores.
- MWAA: su costo fijo supera D02. Entra con más DAG, más equipos o reprocesos frecuentes.
- Snowflake: duplicaría copias y permisos (clase 6, láminas 16 y 17). Entra con alta concurrencia de BI.
- Kedro: el notebook declara el DAG, sus rutas y parámetros, y el manifiesto registra las versiones. Entra cuando el pipeline pase de notebook a paquete con más consumidores (clase 5).
- GenAI en producción: solo se diseña. Entra con un caso acotado y una evaluación definida.

## 6. Operación y gobierno

### 6.1 Actualización

| Cambio en origen | Cuándo se refleja |
|---|---|
| Comida nueva o borrada | En `resumen_dia` al instante, porque T2 suma el consumo en su transacción (D24). En gold y en el tablero de producto, en la corrida horaria siguiente si la comida es de los últimos 8 días (ventana de D31); un cambio anterior requiere un reproceso. |
| Lectura del reloj, incluso atrasada | En la corrida horaria siguiente (minuto 10 UTC). Si llega atrasada, gold se recalcula desde la fecha más antigua que cambió (D30); el atraso máximo observado es de 107,7 h (D22). |
| Catálogo de recetas | Una vez al día: C1 lo copia a las 00:30 UTC. |
| Predicción | Una vez al día, con lo recibido hasta las 10:00 UTC. Lo que llega después entra en la predicción del día siguiente. Las predicciones emitidas no se reescriben: conservan lo que se sabía al corte y permiten medir el error real. |
| Modelo | Solo al reentrenar y solo con etiquetas maduras: un día entra unos 5 días después, cuando ya no se esperan lecturas atrasadas. |

### 6.2 Recuperación

El pipeline reutiliza lo implementado y probado en la E2 (§2.4 y §3.3). H1 toma todos los archivos pendientes, incluidos los de una hora perdida. Cada partición se reescribe como la unión de lo existente y el lote, sin repetidos por (`device_id`, `ts_medicion`). Gold se escribe en una carpeta de versión y H12 lo publica cambiando el puntero de forma atómica. H14 confirma los archivos al final: si la corrida falla antes, la siguiente procesa el mismo lote y llega al mismo estado. Hay 2 reintentos cada 5 minutos, con tope de 30, y una sola corrida activa (D29). En la prueba de la E2, una falla simulada en H11 no cambió el puntero ni la marca, y al repetir la corrida sus 84.267 mediciones no se duplicaron.

La predicción sigue el mismo principio. El corte es un parámetro y no la hora actual, de modo que un reintento produce las mismas variables. La escritura inserta o reemplaza por (usuario, `fecha_objetivo`, versión del modelo): repetirla no duplica. Un día no predicho se ejecuta con su corte; como gold retiene solo 3 versiones (D28), sus variables se reconstruyen desde bronze con el ejecutor de la E2. Si la predicción falla, la app muestra el balance sin ella.

### 6.3 Trazabilidad

Cada predicción guarda lo que la clase 7 (lámina 30) asocia a una predicción: usuario seudonimizado, `fecha_objetivo`, predicción en kcal, corte de las variables, versión de gold, versión del modelo y corrida de MLflow, huella del dataset, commit, hash del vector de entrada y marca de tiempo. La app la lee desde `prediccion_dia` con su clave; la copia en `gold/ml` lleva el seudónimo. En el notebook, el seudónimo es un hash con sal fija, solo de demostración, que reemplaza en local a la clave sustituta aleatoria de D55. El proceso de predicción guarda además las variables de cada usuario en `gold/ml/variables_al_corte/`, particionadas por fecha de corte: en producción, la tabla de entrenamiento une esas filas con las etiquetas maduras, como un almacén offline consultado en el corte (clase 5, láminas 45 y 46), y la reconstrucción desde bronze queda para reprocesos y cambios de regla. Así, el reentrenamiento no reprocesa la historia y entrena con lo mismo que se sirvió.

El recorrido hacia atrás sigue la clase 7 (lámina 34): predicción → modelo y su corrida → manifiesto (corte, huellas, commit y `uv.lock`) → tabla de modelamiento al corte → versión de gold → `control/archivos_confirmados` → archivos de bronze. El notebook lo implementa en local con el manifiesto y una tabla de predicciones de prueba con estas columnas, salvo la corrida de MLflow y la marca de tiempo de emisión, que pertenecen a la arquitectura final, y recorre hacia atrás una predicción de ejemplo hasta los archivos de bronze de su corte.

### 6.4 Monitoreo

Se adapta a batch el tablero mínimo de la clase 7 (lámina 27). Los umbrales son propuestas que se calibran con la operación.

| Señal | Corte | Umbral propuesto | Respuesta |
|---|---|---|---|
| Salud de corridas: éxito, duración y archivos pendientes | Por corrida | Falla después de los reintentos o más de 30 min | Alarma en CloudWatch |
| Calidad de entrada: reglas de calidad R2 a R7, atraso p99 y días completos | Por día, modelo de reloj y zona | Desvío frente a la E2 (en la muestra, 2,3 % repetidas y 2,3 % de FC nula; 61 % de días completos con los 300 usuarios) o una lectura con más de 5 días de atraso | Cuarentena o detener en H8 y H11 |
| Deriva de variables y predicciones | Semanal, frente al entrenamiento | Índice de estabilidad poblacional (PSI) mayor que 0,2 | Investigar |
| Desempeño con etiquetas maduras | Semanal, por modelo de reloj, zona y fin de semana | MAE más de 10 % sobre el de la prueba para el modelo vigente (143 kcal en el gasto) dos semanas seguidas | Reentrenar o volver a la versión anterior |

La deriva de concepto solo se detecta con etiquetas posteriores (clase 7, lámina 25), por eso el MAE se mide con unos 5 días de desfase. El modelo se reentrena cada mes, o antes si se cumple el umbral de desempeño. El candidato pasa a producción solo si mejora al vigente y a la referencia; si no, sigue la versión anterior.

### 6.5 Accesos

Son sensibles la frecuencia cardíaca, las kcal, los pasos y las sesiones, como datos relativos a la salud; las comidas, que revelan hábitos alimentarios; el `AuthorId`, que permite reidentificar porque los usuarios aparecen con su nombre en las reseñas públicas (E2 §2.1); y la zona horaria, que da una ubicación aproximada.

| Rol | Qué puede ver | Control |
|---|---|---|
| Pipeline | Escribe bronze, silver, gold, `gold/ml`, `resumen_dia` y `prediccion_dia` | Rol de servicio por prefijo |
| Ingeniería de datos | Bronze y silver, solo ante incidentes | Acceso temporal auditado |
| Ciencia de datos | `gold/ml` y vistas de gold con seudónimo; sin bronze ni `AuthorId` | Prefijo propio |
| Producto y BI | Vistas agregadas con 10 o más usuarios por celda | Athena y QuickSight |
| Usuario de la app | Solo sus filas | Acceso por clave con su identidad |
| Asistente GenAI | Solo metadatos de operación | Rol de solo lectura |

Los permisos se aplican con IAM por prefijo de S3 para que valgan cualquiera sea la herramienta (clase 6, lámina 19): Lake Formation no gobierna las lecturas directas de DuckDB, por eso cada audiencia tiene tablas propias. Los datos se cifran con KMS, viajan con TLS y CloudTrail registra los accesos.

Hoy gold guarda el `AuthorId` en `dim_usuario` y en la clave de la versión sin reloj (D36). Se reemplaza por una clave sustituta aleatoria, cuya correspondencia queda en una tabla restringida de la base operacional. Esto matiza D25: no hace falta anonimizar antes de guardar, pero sí seudonimizar antes de exponer. Un dato seudonimizado sigue siendo dato personal y mantiene los mismos controles.

Bronze se retiene 13 meses, lo que cambia la regla de no podar de D28. Los snapshots y la tabla de modelamiento guardan solo el seudónimo. La supresión de un usuario lo borra en la base operacional, silver y gold, y elimina la correspondencia de su seudónimo. En bronze, un procedimiento auditado reescribe los archivos horarios que lo contienen y el manifiesto registra la nueva huella, de modo que un dataset anterior se reproduce sin ese usuario.

La Ley 19.628, modificada por la Ley 21.719, trata los datos relativos a la salud como sensibles: su tratamiento requiere el consentimiento expreso del titular para una finalidad informada, que aquí incluye ajustar sugerencias y entrenar el modelo, y el titular puede pedir acceso, rectificación, supresión y oposición. El procedimiento de supresión anterior responde a ese derecho. Aunque los datos del reloj son sintéticos, el diseño los trata como reales.

### 6.6 Componente GenAI (opcional)

Se propone, sin implementarlo, un asistente de solo lectura para consultar la operación, por ejemplo "¿qué versión de datos y de modelo generó esta predicción?". Recupera solo metadatos: `decisiones.md`, manifiestos, `control/` y métricas de monitoreo. No usa reseñas, así que se mantiene D09. Corre en Amazon Bedrock, en la misma región que los datos. Se evalúa con 30 a 50 preguntas de respuesta conocida: se mide la exactitud, si cada respuesta cita su fuente y la tasa de "no sé", con un juez LLM calibrado con revisión humana (clase 8, láminas 21 a 25). Lo recuperado se trata como entrada no confiable (clase 8, láminas 27 a 29).

## 7. Registro de decisiones

`decisiones.md` agrega diez decisiones de la E3 (D46 a D55), cada una con sus alternativas consideradas; cada una indica con qué decisión anterior se relaciona, y las anteriores se conservan sin borrar.

| Decisión de la E3 | Cambia o complementa | Qué cambia |
|---|---|---|
| D46 | Complementa D01 | Define el dataset de ML: una fila por (`AuthorId`, d+1), el balance de d+1 en días completos como objetivo y el corte a las 10:00 UTC de d+1. |
| D47 | Aplica D27 y D34 | Las variables salen de gold reconstruido al corte con el ejecutor de la E2, no de gold final. |
| D48 | Aplica D22 | Separación temporal con una brecha de 5 días, por la madurez de 107,7 h de las etiquetas. |
| D49 | Complementa D32 | Ridge con un conjunto básico y uno ampliado, frente a cuatro referencias triviales, entre ellas la mediana, con MAE y en la muestra de D32. |
| D50 | Complementa D43 | scikit-learn entra al entorno fijado con `uv`. |
| D51 | Cierra la revisión pendiente de D28; reevalúa D17 | La versión de los datos es Parquet con fecha de corte y manifiesto; Delta e Iceberg quedan para más adelante. |
| D52 | Complementa D17 y D26; adopta D45 | Arquitectura final en AWS, con DuckDB en tareas efímeras de ECS Fargate y Spark solo con ×100. |
| D53 | Cambia D29 en lo referido a Airflow | EventBridge Scheduler y Step Functions orquestan; se mantiene una sola corrida activa. |
| D54 | Cambia D02 | El costo pasa a decenas de USD al mes hoy, cientos con Food.com y miles con ×100. |
| D55 | Cambia D25 y la retención de D28; mantiene D09 | Datos del reloj como datos de salud, seudónimo del `AuthorId`, agregados para BI y bronze por 13 meses. |

<div class="horizontal" markdown="1">

## Anexo A. Arquitectura final por capas

![Figura 1. Arquitectura final por capas](anexos/figura_1_arquitectura.png)

<p class="pie">Figura 1. Arquitectura final en AWS por capas, con la plataforma y la función de cada componente. La línea discontinua marca la carga diaria del catálogo. El diagrama se genera con <code>anexos/diagramas_e3.py</code>.</p>

</div>
