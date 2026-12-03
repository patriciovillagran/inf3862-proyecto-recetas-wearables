"""Genera informe.pdf a partir de informe.md (Markdown -> HTML -> Chrome sin interfaz) y cuenta las páginas.

Uso, desde la raíz del repositorio:
    uv run --group informe python herramientas/construir_informe.py entregas/E2 [--vistas carpeta]

Si la carpeta de la entrega tiene un archivo informe.css, se agrega a la hoja de estilo base (por ejemplo, para fijar
el ancho de las columnas de cada tabla). La ruta de Chrome se toma de la variable de entorno CHROME o de las
ubicaciones habituales en Windows, macOS y Linux.
"""
import argparse
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import markdown
import pymupdf

CSS_BASE = """
@page { size: A4; margin: 1.35cm 1.5cm 1.35cm 1.5cm; }
body { font-family: "Segoe UI", Calibri, Arial, sans-serif; font-size: 9.3pt; line-height: 1.3; color: #1a1a1a; }
h1 { font-size: 16pt; margin: 2pt 0 1pt; color: #1f4e79; }
h2 { font-size: 11.2pt; color: #1f4e79; margin: 9pt 0 3pt; border-bottom: 1px solid #c9d6e3; padding-bottom: 1pt; }
h3 { font-size: 10pt; margin: 7pt 0 2pt; color: #1f4e79; }
h2, h3 { break-after: avoid; page-break-after: avoid; }
p:has(+ pre), p:has(+ table) { break-after: avoid; page-break-after: avoid; }
td code { overflow-wrap: anywhere; }
p { margin: 0 0 4.5pt; text-align: justify; }
ul, ol { margin: 0 0 4.5pt; padding-left: 16pt; }
li { margin: 0 0 1.5pt; text-align: justify; }
table { border-collapse: collapse; width: 100%; table-layout: fixed; font-size: 8.1pt; line-height: 1.22; margin: 2pt 0 6pt; }
th { background: #dce9f5; text-align: left; padding: 2.5pt 4pt; border: 1px solid #b7c7d8; }
td { padding: 2pt 4pt; border: 1px solid #c9d6e3; vertical-align: top; }
tr { page-break-inside: avoid; }
code { font-family: Consolas, "Courier New", monospace; font-size: 8pt; }
pre { background: #f5f7fa; border: 1px solid #dde3ea; padding: 4pt 7pt; line-height: 1.22; margin: 2pt 0 5pt;
      page-break-inside: avoid; white-space: pre-wrap; }
pre code { font-size: 7.9pt; }
img { width: 100%; margin: 2pt 0 8pt; }
.salto { page-break-before: always; }
.portada p { margin: 0; text-align: left; }
.portada .curso { font-size: 8.3pt; color: #555; }
.portada .subtitulo { font-size: 11pt; color: #333; margin-bottom: 2pt; }
.portada .autor { font-size: 8.3pt; color: #555; border-bottom: 2px solid #1f4e79; padding-bottom: 4pt; margin-bottom: 2pt; }
"""

UBICACIONES_CHROME = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
]


def buscar_chrome():
    candidatos = [os.environ.get("CHROME")] + UBICACIONES_CHROME
    for ruta in candidatos:
        if ruta and Path(ruta).exists():
            return ruta
    raise FileNotFoundError("No se encontró Chrome; defina la variable de entorno CHROME con su ruta")


def imprimir_pdf(chrome, html, pdf, segundos=120):
    # Perfil nuevo en cada ejecución: un perfil bloqueado por un proceso anterior deja a Chrome esperando.
    perfil = Path(tempfile.mkdtemp(prefix="chrome_perfil_"))
    proceso = subprocess.Popen([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--no-first-run",
                                "--no-default-browser-check", "--disable-extensions", "--disable-sync",
                                "--disable-background-networking", "--disable-component-update",
                                f"--user-data-dir={perfil}", f"--print-to-pdf={pdf}", html.as_uri()],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    limite, previo = time.time() + segundos, -1
    while True:
        if time.time() > limite:
            proceso.kill()
            raise TimeoutError(f"Chrome no generó el PDF en {segundos} s")
        if pdf.exists() and (tam := pdf.stat().st_size) > 0:
            if tam == previo:
                break
            previo = tam
        time.sleep(1)
    proceso.terminate()
    try:
        proceso.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proceso.kill()
    if os.name == "nt":  # en Windows, Chrome deja procesos hijos con el mismo perfil
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name = 'chrome.exe'\" | "
                        f"Where-Object {{ $_.CommandLine -like '*{perfil.name}*' }} | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    shutil.rmtree(perfil, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("entrega", type=Path, help="carpeta con informe.md, por ejemplo entregas/E2")
    parser.add_argument("--vistas", type=Path, help="carpeta donde guardar una imagen por página")
    args = parser.parse_args()
    carpeta = args.entrega.resolve()
    fuente = (carpeta / "informe.md").read_text(encoding="utf-8")
    css = CSS_BASE + ((carpeta / "informe.css").read_text(encoding="utf-8") if (carpeta / "informe.css").exists() else "")
    titulo = next((l[2:].strip() for l in fuente.splitlines() if l.startswith("# ")), carpeta.name)
    if "<h1>" in fuente:
        titulo = fuente.split("<h1>", 1)[1].split("</h1>", 1)[0]
    cuerpo = markdown.markdown(fuente, extensions=["tables", "fenced_code", "md_in_html"])
    html = (f'<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><base href="{carpeta.as_uri()}/">'
            f"<title>{titulo}</title><style>{css}</style></head><body>{cuerpo}</body></html>")
    with tempfile.TemporaryDirectory(prefix="informe_") as tmp:
        ruta_html, pdf_tmp = Path(tmp) / "informe.html", Path(tmp) / "informe.pdf"
        ruta_html.write_text(html, encoding="utf-8")
        imprimir_pdf(buscar_chrome(), ruta_html, pdf_tmp)
        shutil.copyfile(pdf_tmp, carpeta / "informe.pdf")
    doc = pymupdf.open(carpeta / "informe.pdf")
    anexos = next((i for i, p in enumerate(doc) if any(l.strip().startswith("Anexo ") for l in p.get_text().splitlines()[:3])), None)
    print(f"{carpeta.name}/informe.pdf: {doc.page_count} páginas en total"
          + (f"; los anexos empiezan en la página {anexos + 1}" if anexos is not None else ""))
    if args.vistas:
        args.vistas.mkdir(parents=True, exist_ok=True)
        for i, pagina in enumerate(doc):
            pagina.get_pixmap(dpi=80).save(args.vistas / f"pagina_{i + 1}.png")


if __name__ == "__main__":
    main()
