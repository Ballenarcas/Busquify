"""Ficheros de la entrega 1: Informe_XXX.txt y Datos_XXX.txt/.xlsx tras cargar sobre una BD vacía."""

import pytest

from app.entrega import exportar, html_informe_carga, separar_error_accion
from app.composicion import cargar as run_pipeline
from app.dominio.informe import Incidencia
from conftest import FIXTURES

FICHEROS = {"canarias": ("canarias.json", "CAN"), "catalunya": ("catalunya.xml", "CAT"),
            "valenciana": ("valenciana.csv", "CV")}


@pytest.mark.parametrize("fuente", FICHEROS)
def test_genera_informe_y_datos(sesion, tmp_path, fuente) -> None:
    fichero, sigla = FICHEROS[fuente]
    informe = run_pipeline(sesion, fuente, FIXTURES / fichero)
    rutas = exportar(sesion, informe, tmp_path)
    assert {r.name for r in rutas} >= {f"Informe_{sigla}.txt", f"Datos_{sigla}.txt"}

    texto = (tmp_path / f"Informe_{sigla}.txt").read_text(encoding="utf-8")
    assert f"Registros correctos insertados ..................... {informe.correctos}" in texto
    assert "-> cuadra" in texto
    rechazados = [r for r in informe.registros if r.estado == "rechazado"]
    assert len(rechazados) == informe.erroneos
    for r in rechazados:
        assert f"Registro {r.source_id}" in texto

    datos = (tmp_path / f"Datos_{sigla}.txt").read_text(encoding="utf-8")
    assert f"TABLA ENTIDAD ({informe.correctos} filas)" in datos
    assert "TABLA PROVINCIA" in datos and "TABLA LOCALIDAD" in datos


def test_informe_lista_reparados_con_error_y_accion(sesion, tmp_path) -> None:
    informe = run_pipeline(sesion, "valenciana", FIXTURES / "valenciana.csv")
    exportar(sesion, informe, tmp_path)
    texto = (tmp_path / "Informe_CV.txt").read_text(encoding="utf-8")
    reparados = texto.split("ii) REGISTROS REPARADOS")[1].split("iii) REGISTROS RECHAZADOS")[0]
    assert "Registro 1135" in reparados
    assert "Error:" in reparados and "Acción:" in reparados


def test_xlsx_con_una_hoja_por_tabla(sesion, tmp_path) -> None:
    openpyxl = pytest.importorskip("openpyxl")
    informe = run_pipeline(sesion, "canarias", FIXTURES / "canarias.json")
    exportar(sesion, informe, tmp_path)
    libro = openpyxl.load_workbook(tmp_path / "Datos_CAN.xlsx")
    assert libro.sheetnames == ["Provincia", "Localidad", "Entidad"]
    assert libro["Entidad"].max_row == informe.correctos + 1  # cabecera + entidades


@pytest.mark.parametrize("mensaje, error, accion", [
    ("Teléfono con extensión '96 1 Ext2': se guarda '96 1'", "Teléfono con extensión '96 1 Ext2'", "Se guarda '96 1'"),
    ("Email sin punto en el dominio 'a@bcom' -> 'a@b.com'", "Email sin punto en el dominio 'a@bcom'", "Se corrige a 'a@b.com'"),
    ("CP de 4 dígitos '8001' completado a '08001'", "CP de 4 dígitos '8001'", "Se completa a '08001'"),
    ("x_25830/y_25830 vacíos: coordenadas tomadas del WKT", "x_25830/y_25830 vacíos", "Coordenadas tomadas del WKT"),
])
def test_separar_error_accion(mensaje, error, accion) -> None:
    assert separar_error_accion(Incidencia(mensaje=mensaje, severidad="reparado", campo="x")) == (error, accion)


def test_html_del_informe_de_carga_tiene_informe_y_estado_de_la_bd() -> None:
    """informe-carga-XXX.pdf: por fuente, su informe y las tablas del almacén, con el texto escapado."""
    tablas = {"Provincia": [("46", "València")], "Localidad": [("46250", "València", "46")], "Entidad": []}
    html = html_informe_carga([("valenciana", "iii) REGISTROS RECHAZADOS <ninguno> & fin", tablas)], "Grupo M11-01")
    assert "Comunitat Valenciana (CV)" in html
    assert "&lt;ninguno&gt; &amp; fin" in html and "<ninguno>" not in html
    assert "Tabla Provincia</b> (1 filas)" in html and "<td>València</td>" in html
    assert "Tabla Entidad</b> (0 filas)" in html
