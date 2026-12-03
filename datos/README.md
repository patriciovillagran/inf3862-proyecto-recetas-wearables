# Datos

Los datos no se suben al repositorio: el archivo comprimido pesa 464 MB y los Parquet de Food.com superan el límite de 100 MB por archivo de GitHub. Esta carpeta solo contiene estas instrucciones.

## Cómo obtenerlos

1. Descargar `datos_proyecto_INF3862.zip` desde el curso INF3862 en Canvas, en el material del proyecto.
2. Descomprimirlo dentro de esta carpeta, de modo que quede así:

```text
datos/
  datos_proyecto_INF3862/
    LEEME.md
    foodcom/
      recipes.parquet      522.517 recetas (179 MB)
      reviews.parquet      1.401.982 reseñas (174 MB); la E2 solo lee sus AuthorId, para el análisis de escala
    wearable/
      LEEME.md             diccionario de datos del reloj
      dispositivos.csv     315 relojes vinculados a 300 usuarios
      comidas.csv          22.106 comidas registradas
      sesiones.jsonl       4.840 sesiones de actividad
      mediciones/          1.449 archivos AAAA-MM-DD/HH.jsonl.gz, por fecha y hora de recepción
```

El notebook de la E2 verifica al comenzar que exista `datos/datos_proyecto_INF3862/wearable/dispositivos.csv`.

## Uso por entrega

- E1: se usó el conjunto completo solo para perfilar los datos (volúmenes, repetidos, atrasos y supuestos de cálculo). Los resultados están en el anexo D del informe.
- E2: el notebook lee todos los archivos de mediciones, que entran completos a bronze, y procesa en silver y gold una muestra de usuarios: los que cumplen `AuthorId % 3 = 2`. Son 102 usuarios con 107 relojes (62 Pulso S y 45 FitBand 2), de las cuatro zonas horarias, con 2 cambios de reloj en que los vínculos se solaparon. Suman 5.107.616 mediciones crudas (4.991.935 sin repetir) en todo el período entregado, de diciembre de 2007 a febrero de 2008, 1.720 sesiones y 7.297 comidas. La muestra incluye el lote real más atrasado (5 días). No se seleccionan semanas: se usa el período completo, porque la tasa de reposo mira 28 días hacia atrás y el recálculo necesita los atrasos reales. Con la variable de entorno `E2_MUESTRA=todos`, el mismo notebook procesa los 300 usuarios.
