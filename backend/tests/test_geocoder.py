"""Geocodificador (scraper Selenium): caché persistente, lectura de la web y descarte de resultados
incoherentes. Sin red ni navegador: se simula lo que devolvería la web."""

import json

from app.servicios.conversor.geocodificador import Geocodificador, _interpretar


def respuesta(lat, lon, direccion):
    """Lo que el scraper lee de gps-coordinates.net (latitud, longitud y el campo 'address')."""
    return [_interpretar(str(lat), str(lon), direccion)]


def geocodificador_falso(tmp_path, respuestas):
    """Geocodificador sin navegador: cada búsqueda devuelve la siguiente respuesta de la lista."""
    g = Geocodificador(tmp_path / "cache.json", activo=False)
    pendientes = list(respuestas)
    g._consultar = lambda tipo, texto: pendientes.pop(0) if pendientes else None
    return g


def test_interpretar_direccion_de_la_web() -> None:
    lugar = _interpretar("28.478262", "-16.3089381", "Calle el Drago, 38207 La Cuesta, Spain")
    assert lugar["address"] == {"postcode": "38207", "city": "La Cuesta"}
    assert (lugar["lat"], lugar["lon"]) == (28.478262, -16.3089381)


def test_interpretar_no_encontrado() -> None:
    # Sin resultado la web devuelve el país entero (centro de España): no vale.
    assert _interpretar("40", "-4", "Spain") is None
    assert _interpretar("", "", "") is None


def test_direccion_encontrada(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [respuesta(28.09, -15.45, "Calle Lomo la Plana, 28, 35013 Las Palmas de Gran Canaria, Spain")])
    r = g.buscar("Calle Lomo La Plana 28", "Las Palmas de Gran Canaria", None, "Las Palmas", "35")
    assert (r.latitud, r.longitud, r.codigo_postal, r.precision) == (28.09, -15.45, "35013", "direccion")


def test_calle_homonima_de_otro_municipio_se_descarta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [
        respuesta(41.45, 2.20, "Carrer del Fonollar, 14, 08911 Badalona, Spain"),  # en Badalona: se descarta
        respuesta(41.38, 2.17, "Barcelona, Catalonia, Spain"),                      # cae al municipio
    ])
    r = g.buscar("Fonollar 14", "Barcelona", "08003", "Barcelona", "08")
    assert r.precision == "municipio" and r.latitud == 41.38


def test_web_devuelve_el_municipio_en_vez_de_la_calle(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [
        respuesta(28.4857, -16.3159, "38200 San Cristóbal de La Laguna, Spain"),  # no conoce la calle
        respuesta(28.4857, -16.3159, "San Cristóbal de La Laguna, Canary Islands, Spain"),
    ])
    r = g.buscar("Calle Inventada 1", "La Laguna", None, "Santa Cruz de Tenerife", "38")
    assert r.precision == "municipio"


def test_resultado_de_otra_provincia_se_descarta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [respuesta(40.0, -3.0, "Calle Mayor, 1, 28001 Antigua, Spain"), None])
    assert g.buscar("Calle Mayor 1", "Antigua", None, "Las Palmas", "35") is None


def test_cache_persistente_evita_abrir_el_navegador(tmp_path) -> None:
    ruta = tmp_path / "cache.json"
    lugar = _interpretar("39.0", "-0.5", "Carrer de Prova, 1, 46001 València, Spain")
    ruta.write_text(json.dumps({"reverse|39.000000,-0.500000": lugar}), encoding="utf-8")
    # activo=False: si no estuviera en la caché, devolvería None sin abrir el navegador.
    g = Geocodificador(ruta, activo=False)
    assert g.codigo_postal_inverso(39.0, -0.5) == "46001"


def test_calle_de_un_barrio_cercano_se_acepta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [
        respuesta(28.478262, -16.3089381, "Calle el Drago, 38207 La Cuesta, Spain"),  # barrio de La Laguna
        respuesta(28.4857715, -16.3159422, "San Cristóbal de La Laguna, Canary Islands, Spain"),
    ])
    r = g.buscar("Calle El Drago 6", "La Laguna", None, "Santa Cruz de Tenerife", "38")
    assert (r.precision, r.codigo_postal) == ("direccion", "38207") and r.nota


def test_cache_olvida_resultados_fuera_de_espana(tmp_path) -> None:
    ruta = tmp_path / "cache.json"
    bueno = _interpretar("39.0", "-0.5", "Carrer de Prova, 1, 46001 València, Spain")
    malo = {"lat": 39.46, "lon": -0.39, "direccion": "New York", "address": {"postcode": None, "city": None}}
    ruta.write_text(json.dumps({"reverse|39.000000,-0.500000": bueno, "reverse|39.460000,-0.390000": malo,
                                "search|x": [malo]}), encoding="utf-8")
    g = Geocodificador(ruta, activo=False)
    assert g.codigo_postal_inverso(39.0, -0.5) == "46001"
    assert set(g._cache) == {"reverse|39.000000,-0.500000"}
