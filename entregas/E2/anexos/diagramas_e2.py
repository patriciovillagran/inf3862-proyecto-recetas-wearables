"""Diagramas de la Entrega 2: DAG del pipeline y flujo de datos por capas.

Uso: uv run python entregas/E2/anexos/diagramas_e2.py entregas/E2/anexos
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

SALIDA = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
AZUL, AZUL_CLARO, GRIS = "#1f4e79", "#dce9f5", "#555555"
BRONCE, PLATA, ORO, VERDE = "#f3e0cc", "#e8ecef", "#fbf0c9", "#e3f1e3"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})


def lienzo(ancho, alto, xmax, ymax, titulo, ymin=0):
    fig, ax = plt.subplots(figsize=(ancho, alto))
    ax.set_xlim(0, xmax)
    ax.set_ylim(ymin, ymax)
    ax.axis("off")
    ax.set_title(titulo, loc="left", fontsize=11, weight="bold", color=AZUL)
    return fig, ax


def caja(ax, x, y, titulo, detalle, color=AZUL_CLARO, ancho=2.6, alto=1.05, fs_titulo=7.6):
    ax.add_patch(FancyBboxPatch((x, y), ancho, alto, boxstyle="round,pad=0.03", fc=color, ec=AZUL, lw=1.1))
    ax.text(x + 0.09, y + alto - 0.2, titulo, ha="left", va="center", weight="bold", color=AZUL, fontsize=fs_titulo)
    ax.text(x + 0.09, y + alto - 0.43, detalle, ha="left", va="top", fontsize=7.1, color="#222222", linespacing=1.25)
    return {"x": x, "y": y, "w": ancho, "h": alto}


def punto(c, lado):
    return {"der": (c["x"] + c["w"], c["y"] + c["h"] / 2), "izq": (c["x"], c["y"] + c["h"] / 2),
            "arr": (c["x"] + c["w"] / 2, c["y"] + c["h"]), "aba": (c["x"] + c["w"] / 2, c["y"])}[lado]


def flecha(ax, a, lado_a, b, lado_b, estilo="-", curva=0.0):
    ax.add_patch(FancyArrowPatch(punto(a, lado_a), punto(b, lado_b), arrowstyle="-|>", mutation_scale=10,
                                 color=GRIS, lw=1.1, ls=estilo, connectionstyle=f"arc3,rad={curva}"))


def poligonal(ax, puntos, estilo="-"):
    xs, ys = zip(*puntos)
    ax.plot(xs[:-1], ys[:-1], color=GRIS, lw=1.1, ls=estilo)
    ax.add_patch(FancyArrowPatch(puntos[-2], puntos[-1], arrowstyle="-|>", mutation_scale=10, color=GRIS, lw=1.1, ls=estilo))


# ----------------------------------------------------------------------------------------------
# DAG horario y DAG diario
# ----------------------------------------------------------------------------------------------
fig, ax = lienzo(13.0, 6.0, 17.5, 8.6, "DAG del pipeline: corrida horaria (minuto 10 UTC) y carga diaria del catálogo", ymin=0.7)
X = [0.1, 3.0, 5.9, 8.8, 11.7, 14.6]
ax.text(0.1, 8.25, "Corrida horaria: silver", weight="bold", color=GRIS, fontsize=8.5)
t1 = caja(ax, X[0], 6.85, "H1 · detectar_lote", "archivos de bronze cerrados\ny aún sin confirmar")
t2 = caja(ax, X[0], 5.35, "H2 · extraer_operacional", "copia de usuario y vínculos\ny de las comidas recientes")
t3 = caja(ax, X[1], 5.35, "H3 · silver_vinculos", "vigencia efectiva (R8);\ndesfase por zona horaria")
t4 = caja(ax, X[2], 6.85, "H4 · silver_mediciones", "R1 a R4 y R8; reemplaza las\nparticiones de fecha local")
t5 = caja(ax, X[2], 5.35, "H5 · silver_sesiones", "R5; registra las fechas\nque cambiaron")
t6 = caja(ax, X[2], 3.85, "H6 · silver_comidas", "R6 y R7; reemplaza la\nventana extraída")
t7 = caja(ax, X[3], 6.1, "H7 · silver_horas", "agregado por usuario y hora\nde las fechas cambiadas")
t8 = caja(ax, X[4], 5.35, "H8 · validar_silver", "claves únicas en las\nparticiones escritas")
for a, b in ((t2, t3), (t1, t4), (t3, t4), (t3, t5), (t3, t6), (t4, t7), (t5, t7), (t7, t8), (t6, t8)):
    flecha(ax, a, "der", b, "izq")
ax.text(X[0], 5.0, "Carga diaria: catálogo", weight="bold", color=GRIS, fontsize=8.5)
d1 = caja(ax, X[0], 3.85, "C1 · catalogo_bronze", "copia recipes.parquet en\nbronze/catalogo/", BRONCE)
d2 = caja(ax, X[1], 3.85, "C2 · silver_recetas", "valida RecipeId; descarta\nAuthorName y AuthorId", PLATA)
flecha(ax, d1, "der", d2, "izq")
flecha(ax, d2, "der", t6, "izq", estilo=(0, (1, 1.5)))
ax.text(X[1], 2.78, "Corrida horaria: gold y cierre", weight="bold", color=GRIS, fontsize=8.5)
fila = 1.55
t9 = caja(ax, X[0], fila, "H9 · gold_dimensiones", "4 dimensiones en una\nversión nueva de gold", ORO)
t10 = caja(ax, X[1], fila, "H10 · gold_hechos", "recalcula desde la fecha\nmás antigua que cambió", ORO)
t11 = caja(ax, X[2], fila, "H11 · validar_gold", "integridad referencial; si\nfalla, no se publica", ORO)
t12 = caja(ax, X[3], fila, "H12 · publicar_gold", "cambia el puntero\n_actual.json (renombre)", ORO)
t13 = caja(ax, X[4], fila, "H13 · actualizar_resumen_dia", "gasto del día en curso a\nresumen_dia, que lee F", ORO, fs_titulo=6.6)
t14 = caja(ax, X[5], fila, "H14 · confirmar_marca", "registra los archivos\nprocesados", VERDE)
for a, b in ((t9, t10), (t10, t11), (t11, t12), (t12, t13), (t13, t14)):
    flecha(ax, a, "der", b, "izq")
x8 = t8["x"] + t8["w"] / 2
poligonal(ax, [(x8, t8["y"]), (x8, 3.45), (t9["x"] + 0.5, 3.45), (t9["x"] + 0.5, t9["y"] + t9["h"])])
poligonal(ax, [(d2["x"] + d2["w"] / 2, d2["y"]), (d2["x"] + d2["w"] / 2, 3.25), (t9["x"] + 1.6, 3.25), (t9["x"] + 1.6, t9["y"] + t9["h"])], "--")
ax.text(X[5], 6.9, "Frecuencia: cada hora, minuto 10 UTC.\nReintentos: 2, cada 5 minutos, ante\nfallas de entrada y salida; una\n"
        "validación fallida no se reintenta.\nMáximo: 30 minutos por corrida.\n\nCada escritura va a un archivo\n"
        "temporal que se renombra. La marca\nse confirma al final: una corrida\nfallida se repite completa sin\n"
        "duplicar datos.\n\nCatálogo (C1 y C2): una vez al día,\n00:30 UTC. La corrida horaria usa la\n"
        "última versión validada de recetas.", fontsize=7.3, color="#222222", va="top", linespacing=1.3)
ax.text(0.1, 0.9, "Línea discontinua: dependencia de la carga diaria del catálogo.", fontsize=7.2, color=GRIS)
fig.savefig(SALIDA / "figura_1_dag.png", dpi=200, bbox_inches="tight")
plt.close(fig)


# ----------------------------------------------------------------------------------------------
# Flujo por capas
# ----------------------------------------------------------------------------------------------
def columna(ax, x, ancho, titulo, color, elementos, y_sup=7.9, alto=1.0, sep=0.2):
    ax.text(x + ancho / 2, y_sup + 0.35, titulo, ha="center", va="center", weight="bold", color=AZUL, fontsize=9)
    cajas, y = [], y_sup
    for nombre, detalle in elementos:
        y -= alto
        cajas.append(caja(ax, x, y, nombre, detalle, color, ancho, alto))
        y -= sep
    return cajas


fig, ax = lienzo(13.5, 5.6, 18.5, 8.5, "Flujo de datos por capas (ELT)", ymin=0.75)
fuentes = columna(ax, 0.1, 3.0, "Fuentes", "white", [
    ("Sincronización de relojes", "mediciones por hora\ny sesiones terminadas"),
    ("Base operacional", "usuario, vinculacion y comida\n(extracción horaria)"),
    ("Catálogo Food.com", "recipes.parquet (carga diaria)"),
], sep=0.5)
bronze = columna(ax, 3.6, 3.4, "Bronze: crudo, tal como llega", BRONCE, [
    ("mediciones/", "fecha_recepcion=AAAA-MM-DD/\nHH.jsonl.gz; esquema al leer"),
    ("sesiones/", "corte=.../sesiones.jsonl"),
    ("operacional/", "corte=.../: usuario,\nvinculacion y comida"),
    ("catalogo/", "fecha_carga=AAAA-MM-DD/\nrecipes.parquet"),
], alto=0.95, sep=0.3)
silver = columna(ax, 7.5, 3.6, "Silver: Parquet zstd, limpio", PLATA, [
    ("mediciones", "partición fecha_local; esquema único;\nsin repetidos; fc_valida, kcal_anomala"),
    ("horas", "agregado por usuario y hora local;\npartición por mes"),
    ("sesiones, comidas", "sin copias; fecha local; kcal y marca\ndudosa (comidas por mes)"),
    ("vinculos, usuarios, recetas", "vigencia efectiva; recetas sin el\nnombre ni el identificador del autor"),
    ("cuarentena_mediciones", "filas de mediciones/ ilegibles o fuera\nde vigencia, por archivo de origen"),
], alto=0.95, sep=0.33)
gold = columna(ax, 11.6, 3.4, "Gold: una versión por corrida", ORO, [
    ("fact_balance_diario", "usuario y día local;\npartición por mes"),
    ("fact_comida", "una fila por comida;\npartición por mes"),
    ("dimensiones", "dim_usuario (tipo 2), dim_fecha,\ndim_receta, dim_actividad"),
], sep=0.4)
ax.text(11.6, 3.35, "Se publica cambiando el puntero\n_actual.json después de validar.", fontsize=7.2, color=GRIS, va="top")
consumo = columna(ax, 15.5, 2.9, "Consumo", VERDE, [
    ("Tablero (A1)", "usuario: últimos 30 días"),
    ("App: resumen_dia (F)", "gasto del día, cada hora"),
    ("Analistas (A2, A3)", "equipo de producto"),
    ("E3: dataset de ML", "gold reconstruido a una\nfecha de corte (D27)"),
])
for a, la, b, lb in ((fuentes[0], "der", bronze[0], "izq"), (fuentes[0], "der", bronze[1], "izq"),
                     (fuentes[1], "der", bronze[2], "izq"), (fuentes[2], "der", bronze[3], "izq"),
                     (bronze[0], "der", silver[0], "izq"),
                     (bronze[1], "der", silver[2], "izq"), (bronze[2], "der", silver[2], "izq"),
                     (bronze[2], "der", silver[3], "izq"), (bronze[3], "der", silver[3], "izq"),
                     (silver[0], "aba", silver[1], "arr"), (silver[2], "arr", silver[1], "aba"),
                     (silver[1], "der", gold[0], "izq"), (silver[2], "der", gold[0], "izq"),
                     (silver[2], "der", gold[1], "izq"), (silver[3], "der", gold[2], "izq"),
                     (gold[0], "der", consumo[0], "izq"), (gold[0], "der", consumo[1], "izq"),
                     (gold[0], "der", consumo[2], "izq"), (gold[1], "der", consumo[2], "izq"),
                     (gold[0], "der", consumo[3], "izq")):
    flecha(ax, a, la, b, lb)
ax.text(0.1, 1.0, "control/: archivos_confirmados.parquet, marcas.json y las fechas de sesiones pendientes registran lo procesado "
        "y la última versión publicada.", fontsize=7.2, color=GRIS)
fig.savefig(SALIDA / "figura_2_capas.png", dpi=200, bbox_inches="tight")
plt.close(fig)
print(f"Diagramas escritos en {SALIDA}")
