"""Genera informe.pdf con PyMuPDF a partir de informe.md. Uso: python herramientas/construir_informe_pymupdf.py entregas/E3 [carpeta_vistas].

Alternativa a construir_informe.py (sin navegador): cuerpo en A4 vertical, anexo con la figura en A4 apaisado y números de página."""
import re
import sys
import tempfile
from pathlib import Path

import markdown
import pymupdf

carpeta = Path(sys.argv[1]).resolve()
vistas = Path(sys.argv[2]) if len(sys.argv) > 2 else None
fuente = (carpeta / "informe.md").read_text(encoding="utf-8")
cuerpo_md, anexo_md = fuente.split('<div class="horizontal" markdown="1">', 1)
html = markdown.markdown(cuerpo_md, extensions=["tables", "fenced_code", "md_in_html"])
html = html.replace('<div class="portada">', '<div>')

CSS = """
* { font-family: sans-serif; }
body { font-size: 8.6pt; line-height: 1.25; color: #1a1a1a; }
h1 { font-size: 15pt; color: #1f4e79; margin: 0 0 2pt 0; }
h2 { font-size: 11pt; color: #1f4e79; margin: 8pt 0 3pt 0; border-bottom: 1px solid #c9d6e3; }
h3 { font-size: 9.6pt; color: #1f4e79; margin: 6pt 0 2pt 0; }
p { margin: 0 0 4pt 0; text-align: justify; }
p.curso, p.autor { font-size: 7.8pt; color: #555; margin: 0; }
p.subtitulo { font-size: 10pt; color: #333; margin: 0 0 2pt 0; }
ul { margin: 0 0 4pt 0; }
li { margin: 0 0 1pt 0; }
table { border-collapse: collapse; width: 100%; font-size: 7.4pt; margin: 2pt 0 6pt 0; }
th { text-align: left; border: 1px solid #b7c7d8; padding: 2pt 3pt; font-weight: bold; color: #1f4e79; }
td { border: 1px solid #c9d6e3; padding: 1.5pt 3pt; vertical-align: top; }
code { font-family: monospace; font-size: 7.6pt; }
"""

A4 = pymupdf.paper_rect("a4")
margen = 40
area = A4 + (margen, margen, -margen, -margen - 6)
story = pymupdf.Story(html=html, user_css=CSS)
salida = carpeta / "informe.pdf"
tmp = Path(tempfile.gettempdir()) / "informe_cuerpo_e3.tmp.pdf"
escritor = pymupdf.DocumentWriter(str(tmp))
mas = True
while mas:
    dispositivo = escritor.begin_page(A4)
    mas, _ = story.place(area)
    story.draw(dispositivo)
    escritor.end_page()
escritor.close()

doc = pymupdf.open(tmp)
# Anexo: página apaisada con el título, la figura y su pie.
titulo = re.search(r"## (Anexo[^\n]+)", anexo_md).group(1)
imagen = carpeta / re.search(r"\]\(([^)]+\.png)\)", anexo_md).group(1)
pie = re.sub(r"<[^>]+>", "", re.search(r'<p class="pie">(.*?)</p>', anexo_md, re.S).group(1)).strip()
pagina = doc.new_page(width=A4.height, height=A4.width)
pagina.insert_text((margen, margen + 4), titulo, fontsize=12, fontname="hebo", color=(0.12, 0.31, 0.47))
caja = pymupdf.Rect(margen, margen + 14, A4.height - margen, A4.width - margen - 30)
pagina.insert_image(caja, filename=str(imagen), keep_proportion=True)
pagina.insert_textbox(pymupdf.Rect(margen, A4.width - margen - 26, A4.height - margen, A4.width - margen), pie,
                      fontsize=7.8, fontname="helv", color=(0.27, 0.27, 0.27))
total = doc.page_count
for i, p in enumerate(doc):
    texto = f"{i + 1} de {total}"
    ancho = pymupdf.get_text_length(texto, fontname="helv", fontsize=7.5)
    p.insert_text(((p.rect.width - ancho) / 2, p.rect.height - 20), texto, fontsize=7.5, fontname="helv", color=(0.33, 0.33, 0.33))
doc.save(salida, garbage=3, deflate=True)
doc.close()
doc = pymupdf.open(salida)
print(f"{salida.name}: {doc.page_count} páginas (el anexo es la última)")
if vistas:
    vistas.mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(doc):
        p.get_pixmap(dpi=70).save(vistas / f"pagina_{i + 1}.png")
