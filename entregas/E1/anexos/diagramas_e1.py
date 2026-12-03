"""Diagramas de la Entrega 1: entidad-relación (OLTP), estrella (OLAP) y arquitectura inicial."""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

SALIDA = Path(sys.argv[1])
AZUL, AZUL_CLARO, GRIS, VERDE_CLARO, NARANJA_CLARO = "#1f4e79", "#dce9f5", "#555555", "#e3f1e3", "#fbe8d3"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9})


def caja(ax, x, y, titulo, campos, ancho=3.0, color=AZUL_CLARO, discontinua=False, alto_linea=0.27):
    alto = alto_linea * (len(campos) + 1) + 0.15
    ax.add_patch(FancyBboxPatch((x, y), ancho, alto, boxstyle="round,pad=0.02", fc=color, ec=AZUL,
                                lw=1.4, ls="--" if discontinua else "-"))
    ax.add_patch(FancyBboxPatch((x, y + alto - alto_linea - 0.05), ancho, alto_linea + 0.05,
                                boxstyle="round,pad=0.02", fc=AZUL, ec=AZUL, lw=1.4))
    ax.text(x + ancho / 2, y + alto - alto_linea / 2 - 0.03, titulo, ha="center", va="center",
            color="white", weight="bold")
    for i, campo in enumerate(campos):
        ax.text(x + 0.1, y + alto - alto_linea * (i + 1.5) - 0.07, campo, ha="left", va="center", fontsize=8.2)
    return {"x": x, "y": y, "w": ancho, "h": alto}


def punto(c, lado, desplazamiento=0.0):
    return {"izq": (c["x"], c["y"] + c["h"] / 2 + desplazamiento),
            "der": (c["x"] + c["w"], c["y"] + c["h"] / 2 + desplazamiento),
            "arr": (c["x"] + c["w"] / 2 + desplazamiento, c["y"] + c["h"]),
            "aba": (c["x"] + c["w"] / 2 + desplazamiento, c["y"])}[lado]


def relacion(ax, a, la, b, lb, card_a="1", card_b="N", da=0.0, db=0.0):
    (x1, y1), (x2, y2) = punto(a, la, da), punto(b, lb, db)
    ax.plot([x1, x2], [y1, y2], color=GRIS, lw=1.2)
    dx, dy = x2 - x1, y2 - y1
    largo = (dx ** 2 + dy ** 2) ** 0.5
    t = min(0.4, 0.3 * largo) / largo
    for f, texto in ((t, card_a), (1 - t, card_b)):
        ax.text(x1 + dx * f, y1 + dy * f, texto, ha="center", va="center", color=AZUL, weight="bold",
                bbox=dict(fc="white", ec="none", pad=0.5))


def lienzo(ancho, alto, xmax, ymin, ymax, titulo):
    fig, ax = plt.subplots(figsize=(ancho, alto))
    ax.set_xlim(0, xmax)
    ax.set_ylim(ymin, ymax)
    ax.axis("off")
    ax.set_title(titulo, loc="left", fontsize=11, weight="bold", color=AZUL)
    return fig, ax


# ----------------------------------------------------------------------------------------------
# A. Entidad-relación del nivel operacional
# ----------------------------------------------------------------------------------------------
fig, ax = lienzo(11.5, 5.6, 16.4, 0.1, 7.3, "Modelo entidad-relación del nivel operacional (OLTP)")
usuario = caja(ax, 0.2, 5.6, "USUARIO", ["PK user_id (AuthorId)", "nombre", "zona_horaria"])
vinc = caja(ax, 4.4, 5.0, "VINCULACION", ["PK vinculacion_id", "FK user_id", "FK device_id",
                                          "fecha_vinculacion", "fecha_desvinculacion (nula si activa)"], ancho=3.9)
dispo = caja(ax, 9.2, 5.6, "DISPOSITIVO", ["PK device_id", "modelo (Pulso S, FitBand 2)"])
comida = caja(ax, 0.2, 0.7, "COMIDA", ["PK comida_id", "FK user_id", "FK recipe_id", "fecha_hora (UTC)",
                                       "porciones (CHECK > 0)"])
receta = caja(ax, 4.4, 0.3, "RECETA", ["PK recipe_id", "nombre, categoria", "kcal_porcion",
                                       "proteina_porcion", "tiempo_total_min", "ingredientes (JSON)"], ancho=3.9)
sesion = caja(ax, 9.2, 1.0, "SESION", ["PK session_id", "FK device_id", "tipo, inicio, fin",
                                       "distancia_km (nula en fuerza)", "kcal"], ancho=3.3)
medicion = caja(ax, 13.0, 5.45, "MEDICION", ["PK (device_id, ts_medicion)", "ts_recepcion", "fc, pasos, kcal"],
                ancho=3.2, color=NARANJA_CLARO, discontinua=True)
resumen = caja(ax, 13.0, 1.2, "RESUMEN_DIA", ["PK (user_id, fecha)", "FK user_id (USUARIO)",
                                              "kcal_consumidas (T2)", "kcal_gastadas (cada hora)"],
               ancho=3.2, color=VERDE_CLARO, discontinua=True)
relacion(ax, usuario, "der", vinc, "izq")
relacion(ax, dispo, "izq", vinc, "der")
relacion(ax, usuario, "aba", comida, "arr")
relacion(ax, receta, "izq", comida, "der")
relacion(ax, dispo, "aba", sesion, "arr")
relacion(ax, dispo, "der", medicion, "izq")
ax.text(4.4, 4.75, "Regla de integridad: índices únicos parciales en\nVINCULACION (un vínculo activo por reloj y uno\n"
                   "por usuario); el cambio de reloj es una transacción (T1).", fontsize=7.8, color=AZUL, va="top")
ax.text(13.0, 5.2, "Serie de tiempo, solo inserción; vive\nen bronze y silver, fuera de la base\nde la app.",
        fontsize=7.5, color=GRIS, va="top")
ax.text(13.0, 0.95, "Acceso solo por clave, en la misma\nbase; lo lee la consulta F.", fontsize=7.5, color=GRIS,
        va="top")
fig.savefig(SALIDA / "anexo_a_entidad_relacion.png", dpi=200, bbox_inches="tight")
plt.close(fig)

# ----------------------------------------------------------------------------------------------
# A. Esquema estrella del nivel analítico
# ----------------------------------------------------------------------------------------------
fig, ax = lienzo(11.5, 5.1, 16.4, 0.2, 6.9, "Esquema estrella del nivel analítico (OLAP)")
fb = caja(ax, 0.1, 1.85, "fact_balance_diario", ["Grano: una fila por usuario y día local",
                                                 "FK usuario_key, fecha_key",
                                                 "FK actividad_principal_key",
                                                 "kcal_consumidas, kcal_gastadas",
                                                 "balance_kcal, kcal_imputadas",
                                                 "pasos, fc_promedio, minutos_actividad",
                                                 "horas_con_datos, n_sesiones",
                                                 "n_comidas, n_comidas_dudosas",
                                                 "dia_completo"], ancho=5.0, color=NARANJA_CLARO)
fc = caja(ax, 10.5, 2.15, "fact_comida", ["Grano: una fila por comida registrada",
                                         "FK usuario_key, fecha_key, receta_key",
                                         "FK ultima_actividad_key",
                                         "porciones, kcal, proteina_g",
                                         "minutos_desde_ultima_sesion"], ancho=5.2, color=NARANJA_CLARO)
dfecha = caja(ax, 6.2, 4.9, "dim_fecha", ["fecha_key, fecha", "dia_semana, semana, mes", "es_fin_de_semana"], ancho=3.2)
dusu = caja(ax, 6.2, 2.5, "dim_usuario", ["Una fila por reloj vinculado", "usuario_key, AuthorId",
                                          "zona_horaria, uso_nocturno", "modelo_reloj",
                                          "vigente_desde", "vigente_hasta"], ancho=3.2)
dact = caja(ax, 6.2, 0.4, "dim_actividad", ["actividad_key, tipo", "intensidad (alta, moderada,", "sin actividad)"],
            ancho=3.2)
drec = caja(ax, 11.3, 5.0, "dim_receta", ["receta_key, RecipeId", "nombre, categoria", "kcal_porcion",
                                          "proteina_porcion", "tiempo_total_min"], ancho=3.6)
relacion(ax, dfecha, "izq", fb, "der", db=0.7)
relacion(ax, dusu, "izq", fb, "der")
relacion(ax, dact, "izq", fb, "der", db=-0.7)
relacion(ax, dfecha, "der", fc, "izq", db=0.6)
relacion(ax, dusu, "der", fc, "izq")
relacion(ax, dact, "der", fc, "izq", db=-0.6)
relacion(ax, drec, "aba", fc, "arr")
ax.text(0.1, 1.3, "Ambas tablas de hechos comparten las\ndimensiones de fecha, usuario y actividad.",
        fontsize=7.8, color=GRIS, va="top")
fig.savefig(SALIDA / "anexo_a_esquema_estrella.png", dpi=200, bbox_inches="tight")
plt.close(fig)

# ----------------------------------------------------------------------------------------------
# B. Arquitectura inicial
# ----------------------------------------------------------------------------------------------
fig, ax = lienzo(13, 4.9, 18.5, 0.3, 8.0, "")
ANCHO, ALTO = 2.9, 1.1
COL = {"fuentes": 0.2, "recepcion": 4.0, "alm_a": 7.8, "alm_b": 11.6, "consumo": 15.4}
FILA = {1: 5.9, 2: 3.7, 3: 1.5}


def bloque(col, fila, texto, color=AZUL_CLARO):
    x, y = COL[col], FILA[fila]
    ax.add_patch(FancyBboxPatch((x, y), ANCHO, ALTO, boxstyle="round,pad=0.05", fc=color, ec=AZUL, lw=1.3))
    ax.text(x + ANCHO / 2, y + ALTO / 2, texto, ha="center", va="center", fontsize=8.2, linespacing=1.35)


def ruta(puntos, discontinua=False):
    """Polilínea cuyo último tramo termina en flecha."""
    estilo = "--" if discontinua else "-"
    xs, ys = zip(*puntos)
    ax.plot(xs[:-1], ys[:-1], color=GRIS, lw=1.2, ls=estilo)
    ax.annotate("", xy=puntos[-1], xytext=puntos[-2],
                arrowprops=dict(arrowstyle="-|>", color=GRIS, lw=1.2, ls=estilo, shrinkA=0, shrinkB=0))


def nota(x, y, texto, ha="left"):
    ax.text(x, y, texto, fontsize=7.8, style="italic", color=GRIS, ha=ha, va="center")


for x, titulo in [(COL["fuentes"] + ANCHO / 2, "Fuentes"), (COL["recepcion"] + ANCHO / 2, "Recepción"),
                  ((COL["alm_a"] + COL["alm_b"] + ANCHO) / 2, "Almacenamiento"),
                  (COL["consumo"] + ANCHO / 2, "Consumo")]:
    ax.text(x, 7.45, titulo, ha="center", weight="bold", color=AZUL, fontsize=10)
bloque("fuentes", 1, "Aplicación móvil\nusuarios, comidas, relojes")
bloque("fuentes", 2, "Relojes Pulso S y FitBand 2\nmediciones y sesiones")
bloque("fuentes", 3, "Catálogo Food.com\nrecetas (archivo diario)")
bloque("recepcion", 1, "API transaccional\nen línea, < 100 ms")
bloque("recepcion", 2, "Sincronización de relojes\nlotes con horas de atraso")
bloque("recepcion", 3, "Carga batch diaria\nvalida el esquema")
bloque("alm_a", 1, "Base operacional\nrelacional (OLTP)")
bloque("alm_a", 2, "Lakehouse: bronze\narchivos tal como llegan", color=NARANJA_CLARO)
bloque("alm_b", 1, "Resumen del día\nacceso por clave, en la\nbase operacional", color=VERDE_CLARO)
bloque("alm_b", 2, "Lakehouse: silver y gold\ntablas Delta sobre Parquet", color=NARANJA_CLARO)
bloque("consumo", 1, "App: balance de hoy\nlectura por clave", color=VERDE_CLARO)
bloque("consumo", 2, "Tablero de balance diario\nusuario y producto")
bloque("consumo", 3, "Análisis y modelo (E3)\npredicción del balance")

centro = {f: FILA[f] + ALTO / 2 for f in FILA}
der = {c: COL[c] + ANCHO for c in COL}
# Flujos horizontales por fila.
for origen, destino, fila in [("fuentes", "recepcion", 1), ("recepcion", "alm_a", 1), ("alm_a", "alm_b", 1),
                              ("alm_b", "consumo", 1), ("fuentes", "recepcion", 2), ("recepcion", "alm_a", 2),
                              ("alm_a", "alm_b", 2), ("alm_b", "consumo", 2), ("fuentes", "recepcion", 3)]:
    ruta([(der[origen], centro[fila]), (COL[destino], centro[fila])])
nota((der["alm_a"] + COL["alm_b"]) / 2, centro[1] + 0.22, "T2", ha="center")
# Sesiones registradas en la base operacional por el servicio de sincronización.
ruta([(der["recepcion"], FILA[2] + ALTO - 0.1), (COL["alm_a"], FILA[1] + 0.2)])
nota(der["recepcion"] - 0.05, FILA[2] + ALTO + 0.45, "sesiones", ha="right")
# Extracción incremental, cada hora, de la base operacional hacia bronze (comidas y vínculos).
xa = COL["alm_a"] + ANCHO / 2
ruta([(xa, FILA[1]), (xa, FILA[2] + ALTO)], discontinua=True)
nota(xa + 0.1, (FILA[1] + FILA[2] + ALTO) / 2, "extracción cada hora")
# El proceso horario devuelve el gasto depurado del día al resumen.
xr = COL["alm_b"] + ANCHO / 2
ruta([(xr, FILA[2] + ALTO), (xr, FILA[1])])
nota(xr + 0.1, (FILA[1] + FILA[2] + ALTO) / 2, "gasto del día, cada hora")
# Catálogo validado: a silver y a la tabla receta de la base operacional (FK de T2).
xb = COL["alm_b"] + ANCHO / 2
ruta([(der["recepcion"], centro[3]), (xb, centro[3]), (xb, FILA[2])])
nota(COL["alm_a"] + 0.1, centro[3] + 0.22, "catálogo validado a silver")
xc = der["recepcion"] + 0.45
ruta([(xc, centro[3]), (xc, FILA[2] + ALTO + 0.25), (COL["alm_a"] + 0.5, FILA[2] + ALTO + 0.25),
      (COL["alm_a"] + 0.5, FILA[1])])
nota(xc - 0.08, (FILA[2] + FILA[3] + ALTO) / 2, "recetas", ha="right")
nota(xb - 0.12, FILA[2] - 0.5, "proceso batch horario:\nlimpia, deduplica y\nrecalcula los últimos 6 días", ha="right")
# Gold hacia el análisis de la E3.
ruta([(der["alm_b"], centro[2] - 0.3), (der["alm_b"] + 0.4, centro[2] - 0.3), (der["alm_b"] + 0.4, centro[3]),
      (COL["consumo"], centro[3])])
ax.add_patch(FancyBboxPatch((0.2, 0.45), 18.1, 0.6, boxstyle="round,pad=0.05", fc="#f2f2f2", ec=GRIS, lw=1))
ax.text(9.25, 0.75, "Transversal: orquestación de cargas, calidad de datos, control de acceso (datos de salud) "
                     "y monitoreo de atrasos", ha="center", va="center", fontsize=8.3)
fig.savefig(SALIDA / "anexo_b_arquitectura.png", dpi=200, bbox_inches="tight")
plt.close(fig)
print("Diagramas generados en", SALIDA)
