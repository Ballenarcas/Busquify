"""Wrappers REST y conversor de coordenadas."""

import httpx
from fastapi.testclient import TestClient

from app import conversor
from app.etl.extractors import base, get_extractor
from app.etl.transform import build_entidad, geocodificar_entidad
from app.geo import coordinates
from app.wrappers import catalunya

XML = """<?xml version='1.0' encoding='utf-8'?>
<registre_ongd>
  <entitat><n_mero_registre>266</n_mero_registre>
    <nom_de_l_entitat>FundacióServeiGironídePedagogiaSocial</nom_de_l_entitat>
    <codi_postal>17003</codi_postal><municipi>Girona</municipi></entitat>
  <entitat><n_mero_registre>830</n_mero_registre>
    <nom_de_l_entitat>AssociacióperlaInsercióSocialiLaboral</nom_de_l_entitat>
    <codi_postal>08922</codi_postal><municipi>SantaColomadeGramenet</municipi></entitat>
  <entitat><n_mero_registre>838</n_mero_registre>
    <nom_de_l_entitat>AssociacióAmbLesTevesMans</nom_de_l_entitat>
    <codi_postal>17472</codi_postal><municipi>Armentera(L')</municipi></entitat>
</registre_ongd>"""


def test_wrapper_cat_sirve_el_xml_como_json_paginado(tmp_path) -> None:
    path = tmp_path / "Entitats_ONGD.xml"
    path.write_text(XML, encoding="utf-8")

    respuesta = TestClient(catalunya.app).get(
        "/registros", params={"fichero": str(path), "offset": 1, "limit": 1}
    )

    assert respuesta.status_code == 200
    pagina = respuesta.json()
    assert (pagina["total"], len(pagina["registros"])) == (3, 1)
    assert pagina["registros"][0]["n_mero_registre"] == "830"


def test_wrapper_rechaza_ficheros_fuera_de_las_carpetas_permitidas() -> None:
    respuesta = TestClient(catalunya.app).get("/registros", params={"fichero": "C:/Windows/win.ini"})

    assert respuesta.status_code in (403, 404)


def test_wrapper_publica_openapi() -> None:
    assert "/registros" in TestClient(catalunya.app).get("/openapi.json").json()["paths"]


def test_extractor_recorre_todas_las_paginas(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(base, "PAGINA", 2)
    path = tmp_path / "Entitats_ONGD.xml"
    path.write_text(XML, encoding="utf-8")

    filas = list(get_extractor("catalunya").extract(path))

    assert [fila["n_mero_registre"] for fila in filas] == ["266", "830", "838"]


class _WebFalsa:
    def __init__(self, resultado):
        self.resultado = resultado
        self.llamadas = 0

    def buscar(self, direccion):
        self.llamadas += 1
        return self.resultado


def test_geocodificacion_usa_cache(monkeypatch) -> None:
    web = _WebFalsa((41.98, 2.82))
    monkeypatch.setattr(conversor, "obtener_geocodificador", lambda: web)
    cliente = TestClient(conversor.app)

    primera = cliente.get("/geocodificar", params={"direccion": "Plaça Lluís Companys 12, Girona"})
    segunda = cliente.get("/geocodificar", params={"direccion": "plaça lluís companys 12,  girona"})

    assert primera.json()["origen"] == "web"
    assert segunda.json() == {"latitud": 41.98, "longitud": 2.82, "origen": "cache"}
    assert web.llamadas == 1


def test_geocodificacion_fallida_deja_coordenadas_nulas_con_aviso(monkeypatch) -> None:
    monkeypatch.setattr(conversor, "obtener_geocodificador", lambda: _WebFalsa(None))
    entidad, _ = build_entidad(
        "catalunya",
        {"n_mero_registre": "838", "nom_de_l_entitat": "AmbLesTevesMans",
         "adre_a": "Dirección inexistente 999", "codi_postal": "17472", "municipi": "Armentera"},
        1,
    )

    incidencias = geocodificar_entidad(entidad)

    assert entidad["latitud"] is None and entidad["longitud"] is None
    assert [i.severidad for i in incidencias] == ["aviso"]


def test_conversor_caido_deja_aviso_y_no_tumba_la_carga(monkeypatch) -> None:
    def caido():
        raise httpx.ConnectError("sin servicio")

    monkeypatch.setattr(coordinates, "cliente_conversor", caido)
    entidad, incidencias = build_entidad(
        "valenciana",
        {"ni_centro": "29", "nombre": "Centre", "x_25830": "722000", "y_25830": "4375000"},
        1,
    )

    assert entidad["latitud"] is None
    assert any(i.campo == "coordenadas" and i.severidad == "aviso" for i in incidencias)
