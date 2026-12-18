# Plataforma de datos para recetas y relojes inteligentes

Proyecto del curso INF3862 Plataformas Big Data para Data Science (Magíster en Inteligencia Artificial, Pontificia Universidad Católica de Chile). Trabajo individual de Patricio Villagrán.

## Caso de uso

Tablero de balance energético diario. Para cada usuario y día local se comparan las calorías consumidas, según las recetas de Food.com que el usuario registra en la app, con las calorías gastadas, según su reloj inteligente. El tablero tiene una vista para el usuario y otra para el equipo de producto, y apoya la decisión de ajustar las sugerencias de recetas al gasto real de cada persona. En la E3 se agrega una predicción del balance del día siguiente.

## Entregables

| Entrega | Plazo | Informe | Material de apoyo |
|---|---|---|---|
| E1. Diseño de datos | 16-11-2026 | [entregas/E1/informe.pdf](entregas/E1/informe.pdf) | [entregas/E1/anexos/](entregas/E1/anexos/) y fuente del informe en [entregas/E1/informe.md](entregas/E1/informe.md) |
| E2. Ingesta y procesamiento | 30-11-2026 | [entregas/E2/informe.pdf](entregas/E2/informe.pdf) | Notebook [entregas/E2/src/pipeline_e2.ipynb](entregas/E2/src/pipeline_e2.ipynb), diagramas y cifras en [entregas/E2/anexos/](entregas/E2/anexos/), fuente del informe en [entregas/E2/informe.md](entregas/E2/informe.md) |
| E3. Datos para ML y arquitectura final | 14-12-2026 | [entregas/E3/informe.pdf](entregas/E3/informe.pdf) | Notebook [entregas/E3/src/pipeline_e3.ipynb](entregas/E3/src/pipeline_e3.ipynb) (evolución del de la E2), arquitectura, manifiesto y cifras en [entregas/E3/anexos/](entregas/E3/anexos/), fuente del informe en [entregas/E3/informe.md](entregas/E3/informe.md) |

El registro de decisiones del proyecto está en [decisiones.md](decisiones.md).

## Estructura del repositorio

```text
README.md              este archivo
decisiones.md          registro de decisiones (ID, fecha, decisión, alternativas, motivo, entrega)
pyproject.toml         dependencias del proyecto; uv.lock fija sus versiones
datos/README.md        cómo obtener y ubicar los datos (no se suben al repositorio)
herramientas/
  construir_informe.py genera el PDF de un informe a partir de su informe.md (con Chrome)
  construir_informe_pymupdf.py  genera el PDF sin navegador, con PyMuPDF (se usó para la E3)
entregas/
  E1/
    informe.pdf        informe de la E1 (3 páginas más anexos)
    informe.md         fuente del informe
    anexos/            diagramas entidad-relación, estrella y de arquitectura, y el script que los genera
  E2/
    informe.pdf        informe de la E2
    informe.md         fuente del informe
    src/
      pipeline_e2.ipynb  pipeline completo: bronze, silver, gold, consultas, medición, pruebas y escala
    anexos/            DAG y flujo por capas, el script que los genera, resultados_e2.json con las cifras del informe
                       y resultados_e2_todos.json con la validación sobre los 300 usuarios
  E3/
    informe.pdf        informe final (integra lo esencial de E1 y E2)
    informe.md         fuente del informe
    src/
      pipeline_e3.ipynb  pipeline de la E2 más la tabla de modelamiento al corte, el modelo base, la versión de los datos y la trazabilidad
    anexos/            diagrama de la arquitectura final y su script, manifiesto_e3.json y resultados_e3.json
lakehouse/             lo genera el notebook (no se versiona)
```

## Datos

Los datos del curso se descargan desde Canvas. Las instrucciones para obtenerlos y ubicarlos, y la muestra que usa la E2, están en [datos/README.md](datos/README.md). Los archivos de datos no se versionan.

## Entorno y ejecución

El entorno se administra con [uv](https://docs.astral.sh/uv/) y usa Python 3.12; `uv.lock` fija las versiones de todas las dependencias. Desde la raíz del repositorio, con los datos ubicados en `datos/`:

```bash
uv sync
uv run jupyter nbconvert --to notebook --execute --inplace entregas/E2/src/pipeline_e2.ipynb
```

La ejecución toma de 3 a 4 minutos en un equipo de 12 hilos y 31,7 GiB de memoria, y ocupa cerca de 1,5 GB en `lakehouse/`. Para abrirlo de forma interactiva se puede usar `uv run --with notebook jupyter notebook` o cualquier editor que use el kernel de `.venv`. Para correrlo con los 300 usuarios se define la variable de entorno `E2_MUESTRA=todos` y se escribe el resultado en otro notebook, para no reemplazar el que se entrega (los archivos `*.nbconvert.ipynb` no se versionan):

```bash
E2_MUESTRA=todos uv run jupyter nbconvert --to notebook --execute --output pipeline_e2_todos.nbconvert.ipynb entregas/E2/src/pipeline_e2.ipynb
```

En PowerShell, la variable se define antes con `$env:E2_MUESTRA = "todos"`. Esa corrida escribe en `lakehouse/principal_todos/` y `lakehouse/pruebas_todos/`, y sus cifras en `entregas/E2/anexos/resultados_e2_todos.json`.

El notebook de la E3 conserva las secciones 0 a 6 de la E2 y agrega la tabla de modelamiento, el modelo base, el manifiesto y las predicciones de prueba. Con la muestra tarda unos 5 minutos y escribe en `lakehouse/e3/`; con `E3_MUESTRA=todos` procesa los 300 usuarios:

```bash
uv run jupyter nbconvert --to notebook --execute --inplace entregas/E3/src/pipeline_e3.ipynb
```

El manifiesto `entregas/E3/anexos/manifiesto_e3.json` registra la huella de los datos fuente, el commit, `uv.lock`, los cortes y la huella de la tabla: al volver a ejecutar con los mismos datos y el mismo entorno, la huella debe coincidir. En carpetas sincronizadas con OneDrive conviene crear el entorno con `uv sync --link-mode copy`.

Los diagramas se regeneran con:

```bash
uv run python entregas/E2/anexos/diagramas_e2.py entregas/E2/anexos
uv run python entregas/E1/anexos/diagramas_e1.py entregas/E1/anexos
uv run python entregas/E3/anexos/diagramas_e3.py entregas/E3/anexos
```

El PDF de un informe se genera con Chrome sin interfaz (la ruta se puede indicar con la variable de entorno `CHROME`):

```bash
uv run --group informe python herramientas/construir_informe.py entregas/E2
```

El PDF de la E3 se generó sin navegador, porque Chrome sin interfaz dejó de funcionar en el equipo de desarrollo:

```bash
uv run --group informe python herramientas/construir_informe_pymupdf.py entregas/E3
```
