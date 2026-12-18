"""Ficheros de la primera entrega (instrucciones post-demo).

Para cada extractor, tras cargar su fichero en una base de datos VACÍA, se generan:
  - Informe_XXX.txt: informe de carga detallado (correctos insertados, reparados con el error y la
    acción correctiva, rechazados con el error).
  - Datos_XXX.txt y Datos_XXX.xlsx: las tablas resultantes (Provincia, Localidad, Entidad) en forma tabular.
siendo XXX = CV, CAN o CAT.

Desde backend/:  python -m app.cli entrega [--zip M11-XX]
"""

import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .infraestructura.persistencia.modelos import Entidad, Localidad, Provincia
from .dominio.informe import Incidencia, PipelineReport, ResultadoRegistro

SIGLAS = {"valenciana": "CV", "canarias": "CAN", "catalunya": "CAT"}
NOMBRES = {"valenciana": "Comunitat Valenciana", "canarias": "Canarias", "catalunya": "Catalunya"}

# Columnas de cada tabla del almacén, en el orden del esquema global.
COLUMNAS = {
    "Provincia": ("codigo", "nombre"),
    "Localidad": ("codigo", "nombre", "provincia_codigo"),
    "Entidad": ("cod_entidad", "nombre", "ambito", "direccion", "codigo_postal", "longitud", "latitud",
                "contacto", "url", "localidad_codigo", "fuente", "source_id", "descripcion"),
}
MODELOS = {"Provincia": (Provincia, Provincia.codigo), "Localidad": (Localidad, Localidad.codigo),
           "Entidad": (Entidad, Entidad.cod_entidad)}


# ---------------------------------------------------------------------------
# Informe_XXX.txt
# ---------------------------------------------------------------------------
def separar_error_accion(inc: Incidencia) -> tuple[str, str]:
    """Divide el mensaje de una incidencia en (error, acción correctiva).

    Los mensajes de los extractores siguen la forma "<error>: se <acción>" o "<error> -> <valor nuevo>".
    """
    mensaje = inc.mensaje.strip()
    if m := re.match(r"(.+?):\s+(se\s.+)$", mensaje, re.S):
        error, accion = m.group(1), m.group(2)
        return error, accion[0].upper() + accion[1:]
    if " -> " in mensaje:
        error, nuevo = mensaje.split(" -> ", 1)
        return error, f"Se corrige a {nuevo}"
    if m := re.match(r"(.+?)\s+completado\s+a\s+(.+)$", mensaje):
        return m.group(1), f"Se completa a {m.group(2)}"
    if m := re.match(r"(.+?):\s+(.+)$", mensaje):
        return m.group(1), m.group(2)[0].upper() + m.group(2)[1:]
    if inc.severidad == "reparado":
        return f"Dato ausente o incorrecto en el campo '{inc.campo}'", mensaje
    return mensaje, "Ninguna"


def _titulo_registro(n: int, r: ResultadoRegistro) -> str:
    return f"  {n}. Registro {r.source_id or '(sin identificador)'}" + (f" - {r.nombre}" if r.nombre else "")


def _linea_incidencia(inc: Incidencia, con_accion: bool = True) -> list[str]:
    campo = inc.campo or "-"
    if not con_accion:
        etiqueta = "Error" if inc.severidad == "error" else "Aviso"
        return [f"       [{campo}] {etiqueta}: {inc.mensaje}"]
    error, accion = separar_error_accion(inc)
    return [f"       [{campo}] Error:  {error}", f"       {' ' * (len(campo) + 2)} Acción: {accion}"]


def escribir_informe(informe: PipelineReport, ruta: Path) -> None:
    sigla = SIGLAS.get(informe.fuente, informe.fuente.upper())
    insertados = [r for r in informe.registros if r.estado == "insertado"]
    rechazados = [r for r in informe.registros if r.estado == "rechazado"]
    reparados = [r for r in insertados if any(i.severidad == "reparado" for i in r.incidencias)]
    con_avisos = [r for r in insertados if any(i.severidad == "aviso" for i in r.incidencias)]
    sin_incidencias = [r for r in insertados if not r.incidencias]
    duplicados = [i for i in informe.incidencias if i.campo == "duplicado"]
    generales = [i for i in informe.incidencias if i.source_id is None]
    errores_fichero = [i for i in generales if i.severidad == "error"]

    L: list[str] = []
    sep = "=" * 100
    L += [sep, f"INFORME DE CARGA - {NOMBRES.get(informe.fuente, informe.fuente)} ({sigla})", sep,
          f"Fichero de origen: {Path(informe.fichero).name}",
          f"Fecha de ejecución: {datetime.now():%d/%m/%Y %H:%M}",
          "Estado inicial del almacén: base de datos vacía", ""]

    L += ["RESUMEN", "-" * 100,
          f"  Registros leídos del fichero ............................ {informe.total}"]
    if informe.duplicados:
        L.append(f"  Registros duplicados en el fichero ...................... {informe.duplicados}  "
                 "(descartados: se conserva la primera aparición)")
    L += [f"  i)   Registros correctos insertados ..................... {informe.correctos}",
          f"         - sin ninguna incidencia ........................... {len(sin_incidencias)}",
          f"         - reparados (ver apartado ii) ...................... {len(reparados)}",
          f"         - con avisos (ver apartado iv) ..................... {len(con_avisos)}",
          f"  ii)  Registros reparados .................................. {len(reparados)}",
          f"  iii) Registros rechazados ................................. {len(rechazados)}",
          f"  Comprobación: {informe.total} leídos = {informe.correctos} insertados + {len(rechazados)} rechazados"
          + (f" + {informe.duplicados} duplicados" if informe.duplicados else "")
          + (" -> cuadra" if informe.total == informe.correctos + len(rechazados) + informe.duplicados else " -> NO CUADRA"),
          ""]
    if errores_fichero:
        L += ["ERRORES QUE IMPIDEN LEER EL FICHERO", "-" * 100]
        L += [f"  - {i.mensaje}" for i in errores_fichero] + [""]

    L += ["i) REGISTROS CORRECTOS INSERTADOS", "-" * 100,
          f"  {informe.correctos} registros insertados en el almacén (ver Datos_{sigla}.txt).", ""]

    L += ["ii) REGISTROS REPARADOS (error detectado y acción correctiva)", "-" * 100]
    if not reparados:
        L.append("  Ninguno.")
    for n, r in enumerate(reparados, 1):
        L.append(_titulo_registro(n, r))
        for i in r.incidencias:
            if i.severidad == "reparado":
                L += _linea_incidencia(i)
    L.append("")

    L += ["iii) REGISTROS RECHAZADOS (no se insertan)", "-" * 100]
    if not rechazados:
        L.append("  Ninguno.")
    for n, r in enumerate(rechazados, 1):
        L.append(_titulo_registro(n, r))
        for i in r.incidencias:
            if i.severidad == "error":
                L += _linea_incidencia(i, con_accion=False)
    L.append("")

    if duplicados:
        L += ["REGISTROS DUPLICADOS EN EL FICHERO (misma clave)", "-" * 100]
        for n, i in enumerate(duplicados, 1):
            accion = ("Se fusionan en una sola entidad (cada fila aporta una subárea)" if "se fusionan" in i.mensaje
                      else "Se inserta la primera aparición y se descartan las demás")
            L += [f"  {n}. Clave {i.source_id}", f"       Error:  {i.mensaje.split(': se ')[0]}",
                  f"       Acción: {accion}"]
        L.append("")

    L += ["iv) AVISOS EN REGISTROS INSERTADOS (dato ausente, descartado o asignado por defecto)", "-" * 100]
    if not con_avisos:
        L.append("  Ninguno.")
    for n, r in enumerate(con_avisos, 1):
        L.append(_titulo_registro(n, r))
        for i in r.incidencias:
            if i.severidad == "aviso":
                L += _linea_incidencia(i, con_accion=False)
    L.append("")

    otros = [i for i in generales if i.severidad != "error"]
    if otros:
        L += ["AVISOS GENERALES DE LA CARGA", "-" * 100] + [f"  - {i.mensaje}" for i in otros] + [""]

    ruta.write_text("\n".join(L), encoding="utf-8")


# ---------------------------------------------------------------------------
# Datos_XXX.txt / Datos_XXX.xlsx
# ---------------------------------------------------------------------------
def leer_tablas(session: Session) -> dict[str, list[tuple[Any, ...]]]:
    tablas = {}
    for tabla, (modelo, orden) in MODELOS.items():
        filas = session.scalars(select(modelo).order_by(orden)).unique().all()
        tablas[tabla] = [tuple(getattr(f, c) for c in COLUMNAS[tabla]) for f in filas]
    return tablas


def _celda(valor: Any) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float):
        return f"{valor:.6f}"
    return re.sub(r"\s*[\r\n]+\s*", " ", str(valor))


def escribir_datos_txt(tablas: dict[str, list[tuple[Any, ...]]], ruta: Path, titulo: str) -> None:
    L = [titulo, ""]
    for tabla, filas in tablas.items():
        cabecera = COLUMNAS[tabla]
        texto = [[_celda(v) for v in fila] for fila in filas]
        anchos = [max([len(c)] + [len(f[k]) for f in texto]) for k, c in enumerate(cabecera)]
        L += [f"TABLA {tabla.upper()} ({len(filas)} filas)",
              " | ".join(c.ljust(a) for c, a in zip(cabecera, anchos)).rstrip(),
              "-+-".join("-" * a for a in anchos)]
        L += [" | ".join(v.ljust(a) for v, a in zip(f, anchos)).rstrip() for f in texto]
        L.append("")
    ruta.write_text("\n".join(L), encoding="utf-8")


def escribir_datos_xlsx(tablas: dict[str, list[tuple[Any, ...]]], ruta: Path) -> bool:
    """Una hoja por tabla. Devuelve False si no está instalado openpyxl."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
    except ImportError:
        return False
    libro = Workbook()
    libro.remove(libro.active)
    for tabla, filas in tablas.items():
        hoja = libro.create_sheet(tabla)
        hoja.append(list(COLUMNAS[tabla]))
        for celda in hoja[1]:
            celda.font = Font(bold=True)
        for fila in filas:
            hoja.append(list(fila))
        hoja.freeze_panes = "A2"
        for k, columna in enumerate(hoja.columns):
            ancho = max(len(str(c.value or "")) for c in columna)
            hoja.column_dimensions[columna[0].column_letter].width = min(max(ancho + 2, 8), 60)
    libro.save(ruta)
    return True


def exportar(session: Session, informe: PipelineReport, salida: Path) -> list[Path]:
    """Escribe Informe_XXX.txt, Datos_XXX.txt y (si hay openpyxl) Datos_XXX.xlsx. Devuelve las rutas."""
    salida.mkdir(parents=True, exist_ok=True)
    sigla = SIGLAS.get(informe.fuente, informe.fuente.upper())
    rutas = [salida / f"Informe_{sigla}.txt", salida / f"Datos_{sigla}.txt"]
    escribir_informe(informe, rutas[0])
    tablas = leer_tablas(session)
    escribir_datos_txt(tablas, rutas[1], f"DATOS DEL ALMACÉN TRAS LA CARGA DE {NOMBRES.get(informe.fuente, '').upper()}"
                                         f" ({sigla}) SOBRE UNA BASE DE DATOS VACÍA")
    xlsx = salida / f"Datos_{sigla}.xlsx"
    if escribir_datos_xlsx(tablas, xlsx):
        rutas.append(xlsx)
    return rutas


# ---------------------------------------------------------------------------
# informe-carga-XXX.pdf (entrega final) y paso de HTML a PDF
# ---------------------------------------------------------------------------
ESTILO_PDF = """
  body { font-family: Arial, sans-serif; font-size: 9pt; color: #111; }
  h1 { font-size: 16pt; } h2 { font-size: 13pt; break-before: page; } h2:first-of-type { break-before: auto; } h3 { font-size: 11pt; margin-top: 1.4em; }
  pre { font-size: 9pt; white-space: pre-wrap; }
  table { border-collapse: collapse; width: 100%; font-size: 7pt; margin-bottom: 1em; }
  th, td { border: 1px solid #999; padding: 2px 4px; text-align: left; vertical-align: top; overflow-wrap: anywhere; }
  th { background: #e6e6e6; }
"""


def html_informe_carga(secciones: list[tuple[str, str, dict[str, list[tuple[Any, ...]]]]], titulo: str) -> str:
    """HTML del informe de carga. Cada sección es (fuente, texto de Informe_XXX.txt, tablas del almacén
    tras cargar esa fuente): primero los registros aceptados, reparados y rechazados, y después el
    estado de la base de datos (tablas Provincia, Localidad y Entidad)."""
    from html import escape

    partes = [f"<h1>{escape(titulo)}</h1>",
              f"<p>Generado el {datetime.now():%d/%m/%Y %H:%M}. Cada fuente se carga sobre una base de datos vacía.</p>"]
    for fuente, informe, tablas in secciones:
        sigla = SIGLAS.get(fuente, fuente.upper())
        partes += [f"<h2>{escape(NOMBRES.get(fuente, fuente))} ({sigla})</h2>",
                   "<h3>Informe de carga: registros aceptados, reparados y rechazados</h3>",
                   f"<pre>{escape(informe)}</pre>",
                   "<h3>Estado de la base de datos tras la carga</h3>"]
        for tabla, filas in tablas.items():
            cabecera = "".join(f"<th>{escape(c)}</th>" for c in COLUMNAS[tabla])
            cuerpo = "".join("<tr>" + "".join(f"<td>{escape(_celda(v))}</td>" for v in fila) + "</tr>" for fila in filas)
            partes.append(f"<p><b>Tabla {tabla}</b> ({len(filas)} filas)</p>"
                          f"<table><thead><tr>{cabecera}</tr></thead><tbody>{cuerpo}</tbody></table>")
    return (f"<!doctype html><html lang='es'><head><meta charset='utf-8'><title>{escape(titulo)}</title>"
            f"<style>{ESTILO_PDF}</style></head><body>{''.join(partes)}</body></html>")


def html_a_pdf(html: str, destino: Path, horizontal: bool = False) -> Path:
    """Imprime un HTML a PDF con el mismo navegador del scraper (Selenium), sin dependencias nuevas."""
    import base64
    import tempfile

    from selenium.common.exceptions import TimeoutException
    from selenium.webdriver.common.print_page_options import PrintOptions
    from selenium.webdriver.support.ui import WebDriverWait

    from .config import get_settings
    from .servicios.conversor.geocodificador import _crear_driver

    with tempfile.TemporaryDirectory() as carpeta:
        pagina = Path(carpeta) / "documento.html"
        pagina.write_text(html, encoding="utf-8")
        driver = _crear_driver(get_settings().geocodificador_navegador, headless=True)
        try:
            # A veces Chrome sigue en su página inicial (data:,) después de get() e imprimiría un PDF
            # en blanco: se comprueba que el documento está cargado y, si no, se vuelve a abrir.
            for _ in range(5):
                driver.get(pagina.as_uri())
                try:
                    WebDriverWait(driver, 10).until(
                        lambda d: d.current_url.startswith("file:")
                        and d.execute_script("return document.readyState") == "complete")
                    break
                except TimeoutException:
                    continue
            else:
                raise RuntimeError(f"El navegador no ha abierto {pagina} para imprimirlo")
            opciones = PrintOptions()
            opciones.orientation = "landscape" if horizontal else "portrait"
            opciones.background = True
            pdf = driver.print_page(opciones)
        finally:
            driver.quit()
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(base64.b64decode(pdf))
    return destino


def comprimir(rutas: list[Path], destino: Path) -> Path:
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        for ruta in rutas:
            z.write(ruta, ruta.name)
    return destino
