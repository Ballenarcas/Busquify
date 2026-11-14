"""Wrappers: transformación SINTÁCTICA. Devuelven los campos y valores del origen, sin interpretarlos."""

import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.wrappers import get_wrapper
from conftest import FIXTURES


def test_wrapper_cv_convierte_csv_a_json() -> None:
    registros = get_wrapper("valenciana").a_json(FIXTURES / "valenciana.csv")
    assert len(registros) == 7
    primero = registros[0]
    # Mismos nombres de columna que el CSV (el BOM no se cuela en la primera).
    assert "WKT" in primero and "x_25830" in primero and "sector" in primero
    # Las comillas dobles escapadas del CSV se interpretan.
    assert primero["nombre"] == 'CENTRO CIVICO-SOCIAL "VIRGEN DEL PILAR"'
    # El wrapper NO limpia valores semánticos: zero@gva.es sigue ahí.
    assert primero["email"] == "zero@gva.es"


def test_wrapper_cv_vacios_son_none() -> None:
    registros = get_wrapper("valenciana").a_json(FIXTURES / "valenciana.csv")
    sin_coordenadas = next(r for r in registros if r["id"] == "90003")
    assert sin_coordenadas["x_25830"] is None


def test_wrapper_cat_convierte_xml_a_json() -> None:
    registros = get_wrapper("catalunya").a_json(FIXTURES / "catalunya.xml")
    assert len(registros) == 6
    assert set(registros[0]) == {
        "n_mero_registre", "nom_de_l_entitat", "naturalesa", "cif_entitat", "adre_a", "codi_postal",
        "municipi", "tel_fon", "tel_fon_m_bil", "correu_electr_nic", "web",
    }
    # Elemento vacío (<web/>) -> None; los saltos de línea internos se conservan.
    acsv = next(r for r in registros if r["n_mero_registre"] == "318")
    assert acsv["web"] is None
    assert "\n" in acsv["tel_fon_m_bil"]


def test_wrapper_can_devuelve_la_lista_tal_cual() -> None:
    registros = get_wrapper("canarias").a_json(FIXTURES / "canarias.json")
    assert len(registros) == 8
    assert registros[0]["direccion_complemento"] == "_U"  # '_U' lo interpreta el extractor, no el wrapper


def test_wrapper_can_rechaza_json_que_no_es_lista(tmp_path) -> None:
    fichero = tmp_path / "malo.json"
    fichero.write_text(json.dumps({"no": "es una lista"}), encoding="utf-8")
    with pytest.raises(ValueError):
        get_wrapper("canarias").a_json(fichero)


def test_api_wrapper_devuelve_json() -> None:
    with TestClient(app) as client, open(FIXTURES / "catalunya.xml", "rb") as f:
        respuesta = client.post("/api/wrappers/catalunya", files={"file": ("catalunya.xml", f, "text/xml")})
    assert respuesta.status_code == 200
    assert len(respuesta.json()) == 6


def test_api_wrapper_desconocido_da_404() -> None:
    with TestClient(app) as client:
        respuesta = client.post("/api/wrappers/galicia", files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")})
    assert respuesta.status_code == 404
