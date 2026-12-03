<div class="portada">
<p class="curso">INF3862 Plataformas Big Data para Data Science · Magíster en Inteligencia Artificial, PUC</p>
<h1>Entrega 1: Diseño de datos</h1>
<p class="subtitulo">Balance energético diario a partir de recetas y relojes inteligentes</p>
<p class="autor">Patricio Villagrán · Noviembre de 2026 · Repositorio: github.com/patriciovillagran/inf3862-proyecto-recetas-wearables</p>
</div>

## 1. Objetivo final del proyecto

El proyecto construye un tablero de balance energético diario. Para cada usuario y día local, el tablero compara las calorías consumidas, según las recetas que el usuario registra en la app, con las calorías gastadas, según su reloj. La tabla siguiente responde las cinco preguntas guía.

| Pregunta | Respuesta |
|---|---|
| Resultado | Un tablero con dos vistas. El usuario ve su consumo, gasto y balance de los últimos 30 días. El equipo de producto ve tendencias por segmento (modelo de reloj, intensidad de la actividad, categoría de receta). En la E3 se agrega una predicción del balance del día siguiente. La decisión que apoya es ajustar las sugerencias de recetas al gasto real de cada persona. |
| Datos | Catálogo de 522.517 recetas (Parquet, 179 MB) y datos de 315 relojes de 300 usuarios: 15,5 millones de mediciones en 61 días (116 MB en JSON comprimido), 4.840 sesiones y 22.106 comidas. Llegan por tres vías: transacciones de la app, lotes de sincronización de los relojes y carga del catálogo. |
| Operaciones | Unificar los dos formatos de reloj, eliminar repetidos, llevar las marcas de tiempo a hora local, estimar las horas sin datos, sumar consumo y gasto por usuario y día, y calcular promedios móviles y comparaciones por segmento. |
| Exigencias | El tablero tolera una hora de retraso. Como hay lotes con hasta 108 horas de atraso, cada carga recalcula el día en curso y los 5 anteriores. Se tolera el error de las horas estimadas (1,4 % del gasto diario en la validación) y que el balance de los días recientes cambie mientras llegan lotes atrasados. No se tolera contar dos veces una medición o una comida, ni tratar un día sin comidas registradas como 0 kcal: esos días se marcan como incompletos. |
| Recursos | Un equipo pequeño que domina SQL y Python, pero no opera clústeres, con un presupuesto supuesto del orden de 100 USD al mes. El volumen cabe en una sola máquina (DuckDB o Spark local) y en almacenamiento de objetos de bajo costo. |

Definiciones operativas. Las calorías consumidas son las kcal por porción de la receta multiplicadas por las porciones registradas. Se verificó que `Calories` es por porción (su mediana no crece con las porciones: va de 212 a 351 kcal entre 1 y 12 porciones) y se asume que el usuario consume todo lo que registra; una comida es dudosa si su receta no existe o supera 3.000 kcal por porción. Las calorías gastadas suman las kcal medidas fuera de las sesiones, las informadas por cada sesión y una estimación para las horas sin datos. Las mediciones dentro de una sesión equivalen a las kcal que informa la sesión, de modo que sumar ambas contaría dos veces el mismo esfuerzo. Las horas sin datos se estiman con la tasa de reposo de cada usuario: el 28 % de los usuarios no usa el reloj de noche y, sin esa estimación, su gasto quedaría unas 570 kcal más bajo cada día. El día se corta según la zona horaria del reloj. El consumo refleja lo que el usuario registra (1,7 comidas por día), no necesariamente todo lo que come. Las reseñas no se usan, porque no aportan al balance. El anexo D detalla estas verificaciones.

## 2. Fuentes y recepción de datos

| Fuente y registro | Tipo y volumen | Recepción | Problemas medidos | Esquema |
|---|---|---|---|---|
| Recetas (Food.com). Un registro es una receta. | Estructurado, con columnas de listas. 522.517 filas, 179 MB en Parquet; unas 67 recetas nuevas al día (promedio 1999-2020). | Carga batch diaria de archivos; latencia aceptable de un día. | `RecipeId` guardado como decimal; tiempos en duración ISO 8601; 751 sin categoría; 35 % sin porciones; 3.111 con 0 kcal (solo un 25 % son bebidas); 7.622 con más de 3.000 kcal por porción, el 86 % de ellas sin porciones. | Al escribir: cambia poco y se valida al cargar. |
| Dispositivos. La vinculación de un reloj con un usuario. | Estructurado (CSV). 315 relojes de 300 usuarios (198 Pulso S, 117 FitBand 2), 20 KB; unas 3 vinculaciones al día. | Transacción en línea desde la app; inmediata. | 15 relojes desvinculados por cambio de reloj; en 6 casos el anterior siguió activo hasta 12 h junto al nuevo; fechas en UTC con la zona horaria en otra columna. | Al escribir: tabla operacional con reglas de integridad. |
| Mediciones. Una lectura del reloj: frecuencia cardíaca, pasos y kcal desde la lectura anterior. | Semiestructurado (JSON por lotes, gzip). 15.540.132 filas en 1.449 archivos, 116 MB comprimidos y 2,2 GB sin comprimir; unos 255 mil registros y 1,9 MB comprimidos al día (7,6 millones al mes). | Lotes por sincronización (unas 9 al día por reloj), archivados por hora de recepción; latencia aceptable de una hora. | Dos formatos con nombres distintos (`device_id` y `dev`; fecha ISO y epoch en ms); 2,2 % repetidos por reintentos; 2,3 % sin frecuencia cardíaca; atraso mediano de 1,3 h y máximo de 108 h; muestreo cada 60 s, 300 s o 10 s; 84 usuarios nunca lo usan de noche. | Al leer en bronze: se guarda el lote tal como llega, porque hay dos formatos y debe poder reprocesarse. Al escribir en silver: se unifica el esquema. |
| Sesiones. Una actividad: caminar, correr, bicicleta o fuerza. | Semiestructurado (JSONL). 4.840 filas, 0,8 MB; unas 80 al día. | Lotes de sincronización; latencia aceptable de una hora. | 48 `session_id` repetidos, copias exactas; distancia nula en las 784 sesiones de fuerza, lo que es esperable. | Al escribir: ambos modelos usan el mismo formato; la PK descarta las copias. |
| Comidas. Una receta preparada por un usuario. | Estructurado (CSV). 22.106 filas, 1 MB; unas 360 al día. | Transacción en línea desde la app; inmediata. | 48 con `RecipeId` inexistente; 110 registradas dos veces en segundos; 584 (2,6 %) con kcal dudosas; 1.169 días-usuario sin mediciones. | Al escribir: la app valida receta y porciones. |

Con los 300 usuarios actuales, las mediciones suman unos 93 millones de registros al año (unos 700 MB comprimidos): basta una sola máquina. La estimación con todos los usuarios de Food.com queda para la E2.

## 3. Estructura de los datos

### 3.1 Nivel operacional (OLTP)

| Entidad | Claves y columnas principales | Modelo | Motivo según el patrón de acceso |
|---|---|---|---|
| usuario | PK `user_id` (AuthorId); nombre, zona_horaria | Relacional | Lecturas y escrituras puntuales por clave, con integridad referencial. |
| dispositivo | PK `device_id`; modelo | Relacional | Catálogo pequeño consultado por clave. |
| vinculacion | PK `vinculacion_id`; FK `user_id`, FK `device_id`; fecha_vinculacion, fecha_desvinculacion | Relacional | Requiere unicidad condicional y transacciones. |
| receta | PK `recipe_id`; nombre, categoría, kcal_porcion, proteina_porcion, tiempo_total_min; ingredientes en JSON | Relacional con columna documental | Se busca por clave; las listas se muestran completas y no se consultan por dentro. |
| comida | PK `comida_id`; FK `user_id`, FK `recipe_id`; fecha_hora, porciones (CHECK > 0) | Relacional | Escrituras pequeñas y frecuentes que deben respetar las FK. |
| sesion | PK `session_id`; FK `device_id`; tipo, inicio, fin, distancia_km, kcal | Relacional | La app las lista por reloj y fecha; la PK descarta las copias que reenvía el reloj. |
| medicion | Clave (`device_id`, `ts_medicion`); ts_recepcion, fc, pasos, kcal | Serie de tiempo, solo inserción | Escrituras masivas por lote y lecturas por rango de tiempo; vive en bronze y silver, no en la base de la app, para no competir con sus transacciones. |
| resumen_dia | PK (`user_id`, fecha); FK `user_id`; kcal consumidas y gastadas | Clave-valor, como tabla de la misma base | Solo se lee por clave exacta (consulta F); T2 suma el consumo y el proceso horario escribe el gasto. |

Regla de integridad. Un reloj puede estar vinculado a un solo usuario a la vez y un usuario puede tener un solo reloj activo. Se implementa con dos índices únicos parciales sobre `vinculacion` (por `device_id` y por `user_id`, donde `fecha_desvinculacion` es nula). Cambiar de reloj exige cerrar el vínculo anterior y abrir el nuevo en una sola transacción (T1); en los datos, 6 de los 15 cambios de reloj dejaron dos vínculos activos a la vez, hasta por 12 horas. El diagrama entidad-relación está en el anexo A. Las reseñas, también operacionales, quedan fuera de este caso de uso.

### 3.2 Nivel analítico (OLAP)

La tabla de hechos principal es `fact_balance_diario`, con grano de una fila por usuario y día local (17.499 filas en el período entregado). Sus medidas son kcal_consumidas, kcal_gastadas, balance_kcal, kcal_imputadas, pasos, minutos_actividad, fc_promedio, n_comidas, n_comidas_dudosas, n_sesiones, horas_con_datos y dia_completo. Un día es completo si tiene comidas registradas, ninguna dudosa, y al menos 15 horas con mediciones; 10.848 días cumplen la regla. Sus claves apuntan a `dim_usuario`, `dim_fecha` y `dim_actividad`; la actividad principal es el tipo de sesión con más minutos en el día. Una segunda tabla, `fact_comida`, tiene grano de una fila por comida registrada, con porciones, kcal, proteína y minutos desde la última sesión, y claves a usuario, fecha, receta y última actividad; permite analizar qué se come después de entrenar sin perder el detalle de la receta, necesario para decidir qué recetas sugerir.

Las dimensiones son `dim_fecha` (día de la semana, semana, mes, fin de semana), `dim_usuario` (AuthorId, zona horaria, uso nocturno, modelo del reloj y su vigencia; una fila por reloj vinculado, para que los días previos a un cambio conserven el modelo anterior), `dim_receta` (categoría, kcal y proteína por porción, tiempo total) y `dim_actividad` (tipo e intensidad: alta para correr y bicicleta, moderada para caminar y fuerza, y sin actividad). El esquema estrella está en el anexo A.

Ubicación y formato. Se propone un Lakehouse. La capa bronze guarda en almacenamiento de objetos los archivos tal como llegan (JSONL comprimido y CSV). Las capas silver y gold son tablas Delta sobre Parquet, formato columnar y comprimido; Delta permite un MERGE por (`device_id`, `ts_medicion`) para que reprocesar un lote no duplique registros, y conserva versiones para reproducir el dataset de la E3. Un Warehouse por sí solo exigiría transformar antes de guardar y no conservaría el crudo para reprocesar; un Data Lake sin capa de tablas no ofrece MERGE ni versiones, que este caso necesita por los lotes atrasados y repetidos.

Organización física. Ambas capas analíticas son columnares. La tabla silver de mediciones se particiona por fecha local de medición y no por fecha de recepción: el recálculo de 6 días lee solo las particiones de esas fechas, mientras que con la fecha de recepción un mismo día de medición quedaría repartido en hasta cinco carpetas. Las tablas de hechos se particionan por mes: son pequeñas y una partición diaria generaría archivos diminutos; A1 lee solo una o dos particiones. A2 y A3 leen pocas columnas de tablas anchas, que es el caso en que el formato columnar más ayuda.

## 4. Consultas de ejemplo

El pseudocódigo de T1 se presenta a continuación de la tabla y el de las demás consultas, en el anexo C.

| Consulta | Propósito y usuario | Tipo | Justificación | Qué la haría rápida |
|---|---|---|---|---|
| T1 | Vincular un reloj nuevo y cerrar el anterior. La app, al vincular. | OLTP, escritura | Escribe 2 o 3 filas; pocas veces al día; menos de 100 ms; concurrencia baja, pero dos solicitudes simultáneas no deben dejar dos vínculos activos. | Índices únicos parciales; bloqueo de fila. |
| T2 | Registrar una comida y sumar su consumo al resumen del día. La app, cuando el usuario cocina. | OLTP, escritura | Escribe 2 filas en una transacción; unas 360 al día con picos a la hora de comer; menos de 100 ms; concurrencia alta, cada usuario en sus propias filas. | PK y FK indexadas; validación simple con CHECK. |
| T3 | Identificar al dueño de un reloj en el momento de una medición. El servicio de sincronización, por lote. | OLTP, lectura | Lee una o dos filas; una vez por lote, miles al día; menos de 10 ms; concurrencia alta durante las sincronizaciones. | Índice por reloj y fecha; caché del vínculo vigente. |
| A1 | Balance diario y promedio móvil de 7 días de un usuario en los últimos 30 días. El tablero; responde el objetivo. | OLAP | Lee unas 36 filas de gold, que resumen unas 28 mil mediciones del usuario; cada vez que se abre el tablero; uno o dos segundos; muchos usuarios, solo lectura. | Resumen en gold; partición por mes. |
| A2 | Consumo, gasto y balance medios según la intensidad de la actividad del día. Equipo de producto. | OLAP | Lee unas 17 mil filas y 5 columnas; semanal; segundos; pocos analistas. | Lectura columnar; solo días completos. |
| A3 | Categorías de recetas preparadas en las 3 horas posteriores a una sesión intensa, con su proteína media. Equipo de producto. | OLAP | Lee 22 mil comidas; el cruce con 4.792 sesiones por ventana de tiempo se hace al construir gold; mensual; minutos; pocos analistas. | Minutos desde la última sesión ya calculados. |
| F | Balance de hoy en la pantalla de inicio. El usuario de la app. | Frontera | Agrega como OLAP, pero lee una fila de un solo usuario a cada apertura, con menos de 100 ms y concurrencia alta, como OLTP. | Resumen por clave precalculado. |

```sql
BEGIN;
  SELECT vinculacion_id FROM vinculacion
   WHERE (user_id = :u OR device_id = :d) AND fecha_desvinculacion IS NULL
   FOR UPDATE;                                 -- bloquea los vínculos activos
  UPDATE vinculacion SET fecha_desvinculacion = now()
   WHERE (user_id = :u OR device_id = :d) AND fecha_desvinculacion IS NULL;
  INSERT INTO vinculacion (user_id, device_id, fecha_vinculacion) VALUES (:u, :d, now());
COMMIT;                                        -- ante cualquier error: ROLLBACK
```

Sin transacción, si el INSERT falla después del UPDATE, por ejemplo porque otra solicitud vinculó ese reloj entre ambas sentencias, el usuario queda sin reloj y sus mediciones dejan de atribuirse. Con la transacción, ambos cambios ocurren juntos o no ocurre ninguno; los índices únicos, por su parte, impiden dos vínculos activos con o sin transacción.

Consulta de frontera (F). Calcular el balance de hoy en línea sumaría cerca de 950 mediciones aún sin limpiar en cada apertura de la app. Por su forma es analítica, pero por su frecuencia, latencia y alcance (un usuario, un día) se comporta como transaccional. Se clasifica como OLTP de lectura sobre un resumen precalculado: la tabla `resumen_dia`, con acceso solo por clave, vive en la base operacional. T2 suma el consumo en la misma transacción que registra la comida, y el proceso horario de gold escribe el gasto ya depurado, unas 300 filas por hora; en el día en curso solo se estiman las horas sin datos ya transcurridas. No se actualiza el gasto con cada lote: con un atraso mediano de 1,3 horas, hacerlo aportaría poco y exigiría otro componente. Así, F lee una sola fila y no compite con la operación.

## 5. Arquitectura inicial

El anexo B presenta la arquitectura por capacidades. Las fuentes entran por una API transaccional, un servicio de sincronización de lotes y una carga batch diaria del catálogo, que alimenta la tabla `receta` y la capa silver. El almacenamiento se separa según el uso: la base operacional relacional atiende T1 a T3 y guarda el resumen del día que lee F; el Lakehouse, sobre almacenamiento de objetos, guarda bronze, silver y gold, desde donde se sirven A1 a A3, el tablero y, en la E3, el modelo. Un proceso batch horario copia a bronze los cambios de la base operacional, limpia, deduplica, recalcula los últimos 6 días y devuelve el gasto del día al resumen; las consultas analíticas nunca tocan la base de la app.

<div class="salto"></div>

## Anexo A. Modelos de datos

![Modelo entidad-relación](anexos/anexo_a_entidad_relacion.png)

![Esquema estrella](anexos/anexo_a_esquema_estrella.png)

<div class="salto"></div>

## Anexo B. Arquitectura inicial por capacidades

![Arquitectura inicial](anexos/anexo_b_arquitectura.png)

## Anexo C. Pseudocódigo de las consultas

T2. Registrar una comida y sumar su consumo al resumen del día (OLTP, escritura).

```sql
BEGIN;
  INSERT INTO comida (comida_id, user_id, recipe_id, fecha_hora, porciones)
  VALUES (:id_app, :u, :r, now(), :p);         -- id generado por la app; FK y CHECK porciones > 0
  INSERT INTO resumen_dia (user_id, fecha, kcal_consumidas)
  SELECT u.user_id, (now() AT TIME ZONE u.zona_horaria)::date, r.kcal_porcion * :p
    FROM usuario u JOIN receta r ON r.recipe_id = :r
   WHERE u.user_id = :u
  ON CONFLICT (user_id, fecha)
  DO UPDATE SET kcal_consumidas = COALESCE(resumen_dia.kcal_consumidas, 0) + EXCLUDED.kcal_consumidas;
COMMIT;                                        -- ante cualquier error: ROLLBACK
```

Sin transacción, una comida podría quedar guardada sin sumarse al resumen, y el balance de hoy no coincidiría con lo registrado. El `comida_id` lo genera la app, de modo que un reintento choca con la PK, la transacción se revierte y el consumo no se suma dos veces. Las kcal y la fecha local se toman de la base, no del teléfono.

T3. Dueño de un reloj en el momento de una medición (OLTP, lectura).

```sql
SELECT user_id FROM vinculacion
 WHERE device_id = :reloj
   AND fecha_vinculacion <= :ts_medicion
   AND (fecha_desvinculacion IS NULL OR fecha_desvinculacion > :ts_medicion);
```

A1. Balance de los últimos 30 días de un usuario, con promedio móvil de 7 días (OLAP).

```sql
SELECT fecha, kcal_consumidas, kcal_gastadas, balance_kcal, dia_completo, balance_7d
  FROM (SELECT f.fecha, b.kcal_consumidas, b.kcal_gastadas, b.balance_kcal, b.dia_completo,
               AVG(CASE WHEN b.dia_completo THEN b.balance_kcal END)
                 OVER (ORDER BY f.fecha ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS balance_7d
          FROM gold.dim_fecha f
          LEFT JOIN gold.fact_balance_diario b
            ON b.fecha_key = f.fecha_key
           AND b.usuario_key IN (SELECT usuario_key FROM gold.dim_usuario WHERE AuthorId = :u)
         WHERE f.fecha BETWEEN :hoy - 35 AND :hoy) t   -- 6 días previos para la primera ventana
 WHERE fecha >= :hoy - 29
 ORDER BY fecha;
```

Al partir de `dim_fecha`, cada fecha tiene una fila aunque no haya datos, de modo que la ventana abarca 7 días de calendario; la subconsulta reúne todas las versiones del usuario en `dim_usuario`.

A2. Consumo, gasto y balance según la intensidad de la actividad del día (OLAP).

```sql
SELECT a.intensidad, COUNT(*) AS dias,
       AVG(b.kcal_consumidas) AS consumo, AVG(b.kcal_gastadas) AS gasto, AVG(b.balance_kcal) AS balance
  FROM gold.fact_balance_diario b
  JOIN gold.dim_actividad a ON a.actividad_key = b.actividad_principal_key
 WHERE b.dia_completo
 GROUP BY a.intensidad;
```

A3. Qué se cocina en las 3 horas posteriores a una sesión intensa (OLAP).

```sql
SELECT r.categoria, COUNT(*) AS comidas, AVG(c.proteina_g / c.porciones) AS proteina_por_porcion
  FROM gold.fact_comida c
  JOIN gold.dim_actividad a ON a.actividad_key = c.ultima_actividad_key
  JOIN gold.dim_receta r ON r.receta_key = c.receta_key
 WHERE a.intensidad = 'alta' AND c.minutos_desde_ultima_sesion <= 180
   AND r.kcal_porcion <= 3000                  -- excluye recetas con kcal dudosas
 GROUP BY r.categoria
 ORDER BY comidas DESC
 LIMIT 10;
```

F. Balance de hoy (frontera), sobre la tabla `resumen_dia` de la base operacional.

```sql
-- Lectura de la app: una fila por clave
SELECT kcal_consumidas, kcal_gastadas,
       COALESCE(kcal_consumidas, 0) - COALESCE(kcal_gastadas, 0) AS balance
  FROM resumen_dia WHERE user_id = :u AND fecha = :fecha_local;
-- Cada hora, el proceso de gold devuelve el gasto depurado del día, con solo las horas ya transcurridas
INSERT INTO resumen_dia (user_id, fecha, kcal_gastadas)
VALUES (:u, :fecha_local, :kcal_gastadas_gold)
ON CONFLICT (user_id, fecha) DO UPDATE SET kcal_gastadas = EXCLUDED.kcal_gastadas;
```

## Anexo D. Verificaciones sobre los datos entregados

Las cifras provienen de perfilar los archivos entregados con DuckDB, después de unificar los dos formatos de reloj, eliminar repetidos y llevar las marcas de tiempo a la hora local de cada reloj.

| Verificación | Resultado | Uso en el diseño |
|---|---|---|
| ¿Las kcal de la receta son por porción? | La mediana va de 212 a 351 kcal entre 1 y 12 porciones (89 % de las recetas con porciones) y baja a 156 kcal con 24: no crece con las porciones, como ocurriría si fueran kcal de la receta completa. Correlación de rangos de −0,24. | Consumo = kcal por porción × porciones. |
| Recetas con kcal extremas | 7.622 recetas superan 3.000 kcal por porción y el 86 % de ellas no trae porciones (35 % en todo el catálogo), lo que sugiere kcal de la receta completa; 584 comidas usan alguna. Otras 3.111 tienen 0 kcal: solo el 25 % son bebidas, 247 son productos de limpieza o cosmética y 117 comidas usan alguna. | Sobre 3.000 kcal, o con receta inexistente, la comida es dudosa y el día queda incompleto. Las de 0 kcal se aceptan por su bajo impacto (0,5 % de las comidas). |
| Frecuencia de muestreo | Pulso S cada 60 s, FitBand 2 cada 300 s y ambos cada 10 s en sesión. | Las kcal son incrementales y se suman. |
| Uso nocturno del reloj | 84 de 300 usuarios nunca lo usan entre las 23:00 y las 07:00; sus días tienen 15 o 16 horas con datos y la primera lectura de la mañana no acumula la noche. Los otros 216 lo usan todas las noches, salvo 8 en la madrugada del día en que cambiaron de reloj. | Estimar las horas sin datos; atributo `uso_nocturno`. |
| Gasto por día sin estimar la noche | Mediana de 1.823 kcal en días con 23 o 24 horas de datos y de 1.253 kcal en días de 15 o 16 horas. | La brecha de unas 570 kcal es la noche sin medir. |
| Validación de la estimación | La tasa de reposo (p10 de las kcal por hora diurnas del usuario) coincide con su tasa nocturna (razón 1,01). En 5.502 días de 24 horas, borrar la noche y estimarla da un error mediano de 26 kcal (1,4 % del gasto diario), p90 de 4 % y una subestimación media de 13 kcal (0,7 %). Con la estimación, los días de 15 o 16 horas suben a 1.812 kcal. | Gasto = kcal medidas fuera de sesión + sesiones + horas sin datos × tasa de reposo. |
| Mediciones durante las sesiones | Suman las mismas kcal que informa la sesión (razón 1,00 en las 4.792 sesiones distintas), con lecturas cada 10 s. | Las kcal de la sesión reemplazan a esas mediciones: el total no cambia y no depende de que lleguen todas las lecturas de 10 s. |
| Consumo por usuario y día | Mediana de 1.300 kcal (p10 de 296 y p90 de 4.203) en días sin comidas dudosas, tras descartar las comidas registradas dos veces; 1,7 comidas por día. | El consumo refleja lo registrado. |
| Cobertura y días completos | 17.499 días-usuario con algún dato: 16.330 con mediciones y 12.604 con comidas, de los cuales 1.169 no tienen mediciones. 10.848 cumplen la regla de día completo. | `dia_completo`; un día sin comidas no se imputa como 0. |
| Balance en días completos | Mediana de −544 kcal (p10 de −1.610 y p90 de 2.332). | Sugiere que no todas las comidas se registran; el tablero lo presenta como balance registrado. |
| Repetidos | 345.599 mediciones repetidas (2,2 %), quedan 15.194.533 únicas; las 48 sesiones repetidas son copias exactas; 110 comidas de 95 usuarios se registraron dos veces, con la misma receta y porciones, entre 1 y 19 segundos después. | MERGE por (`device_id`, `ts_medicion`); PK en sesiones; `comida_id` generado por la app (T2) y descarte de la segunda copia en silver. |
| Atrasos de recepción | Mediana de 1,3 h, p90 de 7,9 h, p99 de 33,9 h y máximo de 107,7 h; 31 mediciones se reciben cinco días locales después de su fecha de medición. | Recálculo del día en curso y los 5 anteriores. |
| Zonas horarias | Nueva York (143 relojes), Chicago (78), Los Ángeles (62) y Denver (32). | Día local según la zona del reloj. |
