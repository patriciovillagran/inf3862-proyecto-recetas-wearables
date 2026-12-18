"""Diagrama de la Entrega 3: arquitectura final en AWS por capas.

Uso: python diagramas_e3.py <carpeta_de_salida>
Escribe figura_1_arquitectura.png (13 x 7,5 pulgadas, 200 dpi).
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

SALIDA = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
SALIDA.mkdir(parents=True, exist_ok=True)

AZUL, AZUL_CLARO, GRIS = "#1f4e79", "#dce9f5", "#555555"
BRONCE, PLATA, ORO, VERDE = "#f3e0cc", "#e8ecef", "#fbf0c9", "#e3f1e3"
LILA, ROSA, FONDO = "#ece4f3", "#f8e6e6", "#f4f6f8"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})


def caja(ax, x, y, titulo, detalle, color=AZUL_CLARO, ancho=2.6, alto=1.05, fs_titulo=7.4, fs_detalle=6.8):
    ax.add_patch(FancyBboxPatch((x, y), ancho, alto, boxstyle="round,pad=0.03", fc=color, ec=AZUL, lw=1.1, zorder=2))
    ax.text(x + 0.09, y + alto - 0.2, titulo, ha="left", va="center", weight="bold", color=AZUL,
            fontsize=fs_titulo, zorder=3)
    ax.text(x + 0.09, y + alto - 0.42, detalle, ha="left", va="top", fontsize=fs_detalle, color="#222222",
            linespacing=1.25, zorder=3)
    return {"x": x, "y": y, "w": ancho, "h": alto}


def punto(c, lado, dy=0.0, dx=0.0):
    base = {"der": (c["x"] + c["w"], c["y"] + c["h"] / 2), "izq": (c["x"], c["y"] + c["h"] / 2),
            "arr": (c["x"] + c["w"] / 2, c["y"] + c["h"]), "aba": (c["x"] + c["w"] / 2, c["y"])}[lado]
    return (base[0] + dx, base[1] + dy)


def flecha(ax, p, q, estilo="-"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=10, color=GRIS, lw=1.1, ls=estilo,
                                 shrinkA=0, shrinkB=0, zorder=4))


def poligonal(ax, puntos, estilo="-"):
    xs, ys = zip(*puntos)
    ax.plot(xs[:-1], ys[:-1], color=GRIS, lw=1.1, ls=estilo, zorder=4, solid_capstyle="butt")
    flecha(ax, puntos[-2], puntos[-1], estilo)


def rotulo(ax, x, y, texto, ha="center"):
    ax.text(x, y, texto, ha=ha, va="center", fontsize=6.3, color=GRIS, style="italic", zorder=5,
            bbox=dict(fc="white", ec="none", pad=0.5))


fig, ax = plt.subplots(figsize=(13.0, 7.5))
ax.set_xlim(0, 20.0)
ax.set_ylim(0.15, 11.45)
ax.axis("off")
ax.set_title("Arquitectura final en AWS por capas: predicción batch del balance del día siguiente",
             loc="left", fontsize=11, weight="bold", color=AZUL)

# Columnas de las capas 1 a 6 ------------------------------------------------------------------
ANCHOS = [2.75, 2.75, 2.95, 2.95, 2.85, 2.85]
NOMBRES = ["1 · Fuentes", "2 · Ingesta", "3 · Almacenamiento", "4 · Procesamiento",
           "5 · DS/ML", "6 · Consumo"]
X, x = [], 0.2
for ancho in ANCHOS:
    X.append(x)
    x += ancho + 0.5
Y_FONDO, ALTO_FONDO = 3.2, 7.55
for x0, ancho, nombre in zip(X, ANCHOS, NOMBRES):
    ax.add_patch(FancyBboxPatch((x0 - 0.12, Y_FONDO), ancho + 0.24, ALTO_FONDO, boxstyle="round,pad=0.02",
                                fc=FONDO, ec="#c9d3dd", lw=0.8, zorder=0))
    ax.text(x0 + ancho / 2, Y_FONDO + ALTO_FONDO + 0.28, nombre, ha="center", va="center", weight="bold",
            color=AZUL, fontsize=8.6)

# Filas: (y inferior, alto)
F1, F2, F3, F4 = (8.75, 1.35), (7.05, 1.35), (5.15, 1.5), (3.4, 1.45)


def en(col, fila, titulo, detalle, color, **kw):
    return caja(ax, X[col], fila[0], titulo, detalle, color, ANCHOS[col], fila[1], **kw)


# 1 Fuentes
rds = en(0, F1, "App móvil", "Amazon RDS PostgreSQL:\nOLTP de la E1 (T1 a T3),\nresumen_dia y\nprediccion_dia (nueva)", "white")
relojes = en(0, F2, "Relojes inteligentes", "Pulso S y FitBand 2; lotes\npor sincronización, unas 9\nal día por reloj (E1)", "white")
catalogo = en(0, F3, "Catálogo Food.com", "recipes.parquet;\ncarga diaria", "white")

# 2 Ingesta
h2 = en(1, F1, "H2 · extracción", "tarea Fargate; lee la RDS\nen una transacción de\nsolo lectura", AZUL_CLARO)
sincro = en(1, F2, "Sincronización", "ECS Fargate; agrupa los\nlotes por hora; JSONL.gz\npor hora de recepción", AZUL_CLARO)
c1 = en(1, F3, "C1 · catálogo", "tarea Fargate diaria,\n00:30 UTC", AZUL_CLARO)

# 3 Almacenamiento
plata = en(2, F1, "S3 silver y gold", "Parquet zstd; cuarentena en\nsilver; gold con versiones\ny puntero (D28)", PLATA)
bronce = en(2, F2, "S3 bronze", "crudo, tal como llega;\nbase para reprocesar", BRONCE)
gold_ml = en(2, F3, "S3 gold/ml", "tabla de modelamiento al\ncorte y su manifiesto;\npredicciones y artefactos", ORO)

# 4 Procesamiento
duck = caja(ax, X[3], F2[0], "DuckDB 1.4 en Fargate",
            "tareas efímeras (imagen en\nECR) con el SQL y el\nejecutor de la E2\n\n"
            "H1 a H14 cada hora;\nC2 una vez al día;\nH13 actualiza resumen_dia\n\n"
            "Con Food.com, D45: agregar\nlotes y compactar a diario",
            AZUL_CLARO, ANCHOS[3], F1[0] + F1[1] - F2[0])

# 5 DS/ML
mlflow = en(4, F2, "MLflow", "Tracking y Model Registry;\nbase pequeña aparte de la\nRDS; artefactos en S3", LILA)
modelo = en(4, F3, "Modelo · scikit-learn", "entrena con gold/ml;\nreentrena si el error\nsupera un umbral", LILA)
job = en(4, F4, "Predicción diaria", "corte 10:00 UTC de d+1;\nescribe prediccion_dia y\npredicciones trazables", LILA)

# 6 Consumo
athena = en(5, F1, "Amazon Athena", "vistas agregadas de gold;\nsin detalle por usuario", VERDE)
quick = en(5, F2, "Amazon QuickSight", "tablero de producto\n(A2 y A3)", VERDE)
app = en(5, F4, "App móvil", "lee resumen_dia y\nprediccion_dia por clave\nen la RDS (< 100 ms)", VERDE)

# Flechas del flujo principal ------------------------------------------------------------------
flecha(ax, punto(rds, "der"), punto(h2, "izq"))
flecha(ax, punto(relojes, "der"), punto(sincro, "izq"))
flecha(ax, punto(catalogo, "der"), punto(c1, "izq"), "--")
flecha(ax, punto(sincro, "der"), punto(bronce, "izq"))
xg = (X[1] + ANCHOS[1] + X[2]) / 2
poligonal(ax, [punto(h2, "der"), (xg, punto(h2, "der")[1]), (xg, bronce["y"] + 1.05), (bronce["x"], bronce["y"] + 1.05)])
poligonal(ax, [punto(c1, "der"), (xg, punto(c1, "der")[1]), (xg, bronce["y"] + 0.3), (bronce["x"], bronce["y"] + 0.3)], "--")

y_lee = bronce["y"] + 0.55
flecha(ax, (bronce["x"] + bronce["w"], y_lee), (duck["x"], y_lee))
y_esc = plata["y"] + 0.55
flecha(ax, (duck["x"], y_esc), (plata["x"] + plata["w"], y_esc))

# DuckDB reconstruye gold al corte y escribe gold/ml
x_corte = duck["x"] + 0.35
y_corte = gold_ml["y"] + 1.15
poligonal(ax, [(x_corte, duck["y"]), (x_corte, y_corte), (gold_ml["x"] + gold_ml["w"], y_corte)])
rotulo(ax, x_corte + 0.95, (duck["y"] + y_corte) / 2, "gold al corte")

# gold/ml alimenta el entrenamiento y la predicción
y_ent = gold_ml["y"] + 0.45
flecha(ax, (gold_ml["x"] + gold_ml["w"], y_ent), (modelo["x"], y_ent))
rotulo(ax, (gold_ml["x"] + gold_ml["w"] + modelo["x"]) / 2, y_ent + 0.22, "tabla de modelamiento")
x_var = gold_ml["x"] + gold_ml["w"] / 2
y_var = job["y"] + 0.5
poligonal(ax, [(x_var, gold_ml["y"]), (x_var, y_var), (job["x"], y_var)])
rotulo(ax, (x_var + job["x"]) / 2 + 0.4, y_var + 0.22, "variables al corte")

flecha(ax, punto(modelo, "arr"), punto(mlflow, "aba"))
rotulo(ax, punto(modelo, "arr")[0] + 0.62, (modelo["y"] + modelo["h"] + mlflow["y"]) / 2, "registra")
flecha(ax, punto(modelo, "aba"), punto(job, "arr"))
rotulo(ax, punto(modelo, "aba")[0] + 0.82, (modelo["y"] + job["y"] + job["h"]) / 2, "modelo vigente")
flecha(ax, punto(job, "der"), punto(app, "izq"))

# gold hacia Athena y QuickSight por un corredor superior
y_corr = Y_FONDO + ALTO_FONDO - 0.3
x_sal = plata["x"] + plata["w"] / 2
x_ath = athena["x"] + athena["w"] / 2
poligonal(ax, [(x_sal, plata["y"] + plata["h"]), (x_sal, y_corr), (x_ath, y_corr), (x_ath, athena["y"] + athena["h"])])
rotulo(ax, (x_sal + x_ath) / 2, y_corr, "vistas agregadas de gold (Glue Data Catalog)")
flecha(ax, punto(athena, "aba"), punto(quick, "arr"))

ax.text(X[0] + 0.05, 4.8, "Discontinua: carga diaria\ndel catálogo. La app lee por\nclave resumen_dia y\n"
        "prediccion_dia en la RDS\n(capa 1). Cómputo apagado\nentre corridas; el\nalmacenamiento persiste.",
        fontsize=6.5, color=GRIS, va="top", linespacing=1.25)

# Bandas transversales 7 y 8 --------------------------------------------------------------------
def banda(y, alto, nombre, color_fondo, color_caja, elementos):
    ax.add_patch(FancyBboxPatch((0.08, y), 19.84, alto, boxstyle="round,pad=0.02", fc=color_fondo,
                                ec="#c9d3dd", lw=0.8, zorder=0))
    ax.text(0.25, y + alto / 2, nombre, ha="left", va="center", weight="bold", color=AZUL, fontsize=8.6)
    x0, sep = 2.3, 0.22
    for titulo, detalle, ancho in elementos:
        caja(ax, x0, y + 0.1, titulo, detalle, color_caja, ancho, alto - 0.2, fs_titulo=7.2, fs_detalle=6.7)
        x0 += ancho + sep


banda(1.75, 1.2, "7 · Operación", FONDO, AZUL_CLARO, [
    ("Amazon EventBridge Scheduler + AWS Step Functions",
     "horaria (minuto 10 UTC), catálogo (00:30 UTC) y predicción diaria;\n"
     "2 reintentos cada 5 min, tope de 30 min, una corrida activa (candado)", 7.35),
    ("Amazon CloudWatch", "logs, métricas y alarmas por corrida;\navisos por fallas, atrasos y error alto", 4.85),
    ("GitHub Actions y Terraform", "pruebas de código, datos y modelo;\nimagen en ECR; infraestructura con Terraform", 4.85),
])
banda(0.3, 1.25, "8 · Gobierno", FONDO, ROSA, [
    ("AWS IAM", "un rol por servicio y audiencia;\npermisos por prefijo de S3", 4.18),
    ("AWS KMS y AWS CloudTrail", "cifrado SSE-KMS por capa;\nauditoría de los accesos", 4.18),
    ("AWS Glue Data Catalog", "tablas por audiencia: agregadas\n(producto), seudonimizadas (DS)", 4.18),
    ("Seudónimo y linaje", "clave sustituta del AuthorId;\nmanifiestos y decisiones.md", 4.18),
])

fig.savefig(SALIDA / "figura_1_arquitectura.png", dpi=200, bbox_inches="tight")
plt.close(fig)
print(f"Diagrama escrito en {SALIDA / 'figura_1_arquitectura.png'}")
