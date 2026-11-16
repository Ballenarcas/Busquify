"""Geocodificador: caché persistente y descarte de resultados incoherentes (sin red)."""

import json

from app.geo.geocoder import Geocodificador


def respuesta(lat, lon, cp, ciudad):
    return [{"lat": str(lat), "lon": str(lon), "address": {"postcode": cp, "city": ciudad}}]


def geocodificador_falso(tmp_path, respuestas):
    """Geocodificador sin red: cada llamada devuelve la siguiente respuesta de la lista."""
    g = Geocodificador(tmp_path / "cache.json", "http://no-se-usa", activo=False)
    pendientes = list(respuestas)
    g._consultar = lambda endpoint, params: pendientes.pop(0) if pendientes else None
    return g


def test_direccion_encontrada(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [respuesta(28.09, -15.45, "35013", "Las Palmas de Gran Canaria")])
    r = g.buscar("Calle Lomo La Plana 28", "Las Palmas de Gran Canaria", None, "Las Palmas", "35")
    assert (r.latitud, r.longitud, r.codigo_postal, r.precision) == (28.09, -15.45, "35013", "direccion")


def test_calle_homonima_de_otro_municipio_se_descarta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [
        respuesta(41.45, 2.20, "08911", "Badalona"),       # 'Fonollar 14' encontrada en Badalona: se descarta
        respuesta(41.38, 2.17, None, "Barcelona"),         # cae al municipio
    ])
    r = g.buscar("Fonollar 14", "Barcelona", "08003", "Barcelona", "08")
    assert r.precision == "municipio" and r.latitud == 41.38


def test_resultado_de_otra_provincia_se_descarta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [respuesta(40.0, -3.0, "28001", "Antigua"), None])
    assert g.buscar("Calle Mayor 1", "Antigua", None, "Las Palmas", "35") is None


def test_cache_persistente_evita_repetir_peticiones(tmp_path) -> None:
    ruta = tmp_path / "cache.json"
    clave = "reverse?addressdetails=1&format=jsonv2&lat=39.000000&lon=-0.500000&zoom=18"
    ruta.write_text(json.dumps({clave: {"address": {"postcode": "46001"}}}), encoding="utf-8")
    # activo=False: si no estuviera en la caché, devolvería None sin hacer ninguna petición.
    g = Geocodificador(ruta, "http://no-se-usa", activo=False)
    assert g.codigo_postal_inverso(39.0, -0.5) == "46001"


def test_calle_de_un_barrio_cercano_se_acepta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [
        respuesta(28.4783, -16.3089, "38207", "La Cuesta"),  # barrio de La Laguna, a ~1 km del centro
        respuesta(28.4874, -16.3159, None, "La Laguna"),
    ])
    r = g.buscar("Calle El Drago 6", "La Laguna", None, "Santa Cruz de Tenerife", "38")
    assert (r.precision, r.codigo_postal) == ("direccion", "38207") and r.nota
