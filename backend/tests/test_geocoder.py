"""Geocodificador (scraper Selenium de CartoCiudad): caché persistente, lectura de la web y descarte
de resultados incoherentes. Sin red ni navegador: se simula lo que devolvería la web."""

import json
import re

from app.servicios.conversor.geocodificador import (
    Geocodificador, _elegir_candidato, _en_espana, _es_solo_cp, _interpretar, _jsonp,
                              _es_localidad, _es_solo_municipio, _lugar_cartociudad, _misma_calle)


def lugar(lat, lon, direccion):
    """Lugar en el formato del geocodificador ('Calle..., CP Ciudad, Spain'), como _lugar_cartociudad."""
    m = re.search(r"\b(\d{5})\b(?:\s+([^,]+))?", direccion)
    return {"lat": lat, "lon": lon, "direccion": direccion,
            "address": {"postcode": m.group(1) if m else None, "city": m.group(2).strip() if m and m.group(2) else None}}


def respuesta(lat, lon, direccion):
    return [lugar(lat, lon, direccion)]


def geocodificador_falso(tmp_path, respuestas):
    """Geocodificador sin navegador.

    respuestas: lista (cada búsqueda devuelve la siguiente) o dict {inicio del texto buscado: respuesta}
    (las búsquedas que no empiezan por ninguna clave no encuentran nada).
    """
    g = Geocodificador(tmp_path / "cache.json", activo=False)
    g.buscadas = []
    if isinstance(respuestas, dict):
        def consultar(texto, municipio=None):
            g.buscadas.append(texto)
            return next((r for k, r in respuestas.items() if texto.startswith(k)), None)
    else:
        pendientes = list(respuestas)

        def consultar(texto, municipio=None):
            g.buscadas.append(texto)
            return pendientes.pop(0) if pendientes else None
    g._consultar = consultar
    return g


def test_direccion_encontrada(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [respuesta(28.09, -15.45, "Calle Lomo la Plana, 28, 35013 Las Palmas de Gran Canaria, Spain")])
    r = g.buscar("Calle Lomo La Plana 28", "Las Palmas de Gran Canaria", None, "Las Palmas", "35")
    assert (r.latitud, r.longitud, r.codigo_postal, r.precision) == (28.09, -15.45, "35013", "direccion")


def test_calle_homonima_de_otro_municipio_se_descarta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Fonollar": respuesta(41.45, 2.20, "Carrer del Fonollar, 14, 08911 Badalona, Spain"),  # en Badalona
        "08003 Barcelona": respuesta(41.38, 2.17, "Barcelona, Catalonia, Spain"),  # cae al municipio
    })
    r = g.buscar("Fonollar 14", "Barcelona", "08003", "Barcelona", "08")
    assert r.precision == "municipio" and r.latitud == 41.38


def test_web_devuelve_el_municipio_en_vez_de_la_calle(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Calle Inventada": respuesta(28.4857, -16.3159, "38200 San Cristóbal de La Laguna, Spain"),  # no conoce la calle
        "La Laguna": respuesta(28.4857, -16.3159, "San Cristóbal de La Laguna, Canary Islands, Spain"),
    })
    r = g.buscar("Calle Inventada 1", "La Laguna", None, "Santa Cruz de Tenerife", "38")
    assert r.precision == "municipio"


def test_resultado_de_otra_provincia_se_descarta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, [respuesta(40.0, -3.0, "Calle Mayor, 1, 28001 Antigua, Spain"), None])
    assert g.buscar("Calle Mayor 1", "Antigua", None, "Las Palmas", "35") is None


def test_cache_persistente_evita_abrir_el_navegador(tmp_path) -> None:
    ruta = tmp_path / "cache.json"
    ruta.write_text(json.dumps({"cartociudad|search|carrer de prova 1, valència": respuesta(
        39.0, -0.5, "CALLE PROVA 1, 46001 València, Spain")}), encoding="utf-8")
    # activo=False: si no estuviera en la caché, devolvería None sin abrir el navegador.
    g = Geocodificador(ruta, activo=False)
    assert g.buscar_texto("Carrer de Prova 1, València") == (39.0, -0.5)
    assert g.buscar_texto("Otra calle") is None


def test_calle_de_un_barrio_cercano_se_acepta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Calle El Drago": respuesta(28.478262, -16.3089381, "Calle el Drago, 38207 La Cuesta, Spain"),  # barrio
        "La Laguna": respuesta(28.4857715, -16.3159422, "San Cristóbal de La Laguna, Canary Islands, Spain"),
    })
    r = g.buscar("Calle El Drago 6", "La Laguna", None, "Santa Cruz de Tenerife", "38")
    assert (r.precision, r.codigo_postal) == ("direccion", "38207") and r.nota


def test_cache_olvida_busquedas_antiguas_e_inversas_fuera_de_espana(tmp_path) -> None:
    ruta = tmp_path / "cache.json"
    bueno = respuesta(39.0, -0.5, "Carrer de Prova, 1, 46001 València, Spain")
    malo = {"lat": 39.46, "lon": -0.39, "direccion": "New York", "address": {"postcode": None, "city": None}}
    ruta.write_text(json.dumps({"cartociudad|search|prova 1|valència": bueno, "search|prova 1": bueno,
                                "reverse|39.000000,-0.500000": bueno[0], "reverse|39.460000,-0.390000": malo,
                                "reverse|39.100000,-0.500000": None}), encoding="utf-8")
    g = Geocodificador(ruta, activo=False)
    assert set(g._cache) == {"cartociudad|search|prova 1|valència", "reverse|39.000000,-0.500000",
                             "reverse|39.100000,-0.500000"}
    # La inversa sale de la caché sin abrir el navegador (activo=False).
    assert g.codigo_postal_inverso(39.0, -0.5) == "46001"
    assert g.codigo_postal_inverso(39.1, -0.5) is None


def test_interpretar_la_inversa_de_gps_coordinates() -> None:
    lugar = _interpretar("39.0", "-0.5", "Carrer de Prova, 1, 46001 València, Spain")
    assert lugar["address"] == {"postcode": "46001", "city": "València"}
    assert _interpretar("40", "-4", "Spain") is None  # solo el país: no ha encontrado nada
    assert _en_espana("Calle X, 46001 València, Spain") and not _en_espana("New York")


def test_orden_calle_provincia_municipio_cp(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {})
    g.buscar("Carrer Nou 14", "Girona", "17001", "Girona", "17")
    assert g.buscadas == [
        "Carrer Nou 14, Girona, Girona, España",
        "Carrer Nou 14, 17001 Girona, Girona, España",
        "Carrer Nou, Girona, Girona, España",  # por si el número no existe
        "Carrer Nou, 17001 Girona, Girona, España",
        "Nou 14, Girona, España",  # sin el tipo de vía (ni la provincia)
        "Nou 14, 17001 Girona, España",
        "Carrer Nou 14, Girona, España",  # la calle solo con la provincia
        "Girona, Girona, España",
        "17001 Girona, Girona, España",
        "17001, España",
    ]


def test_solo_el_codigo_postal_no_es_una_direccion(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Travesserade": respuesta(41.3888, 2.159, "08006, Spain"),
        "08006 Barcelona": respuesta(41.3874, 2.1686, "Barcelona, Catalonia, Spain"),
    })
    r = g.buscar("Travesserade Gràcia 84", "Barcelona", "08006", "Barcelona", "08")
    assert r.precision == "municipio" and r.latitud == 41.3874


def test_otra_calle_se_descarta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Carrer Rectoria": respuesta(42.17, 3.07, "Carrer Major, 3, 17472 l'Armentera, Spain"),
        "17472 l'Armentera": respuesta(42.172, 3.076, "17472 l'Armentera, Spain"),
    })
    r = g.buscar("Carrer Rectoria 6", "l'Armentera", "17472", "Girona", "17")
    assert r.precision == "municipio"


def test_calle_en_otro_idioma_y_sin_tildes_se_acepta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Calle Rectoría": respuesta(42.1716, 3.0753, "Carrer de la Rectoria, 17472 l'Armentera, Spain"),
    })
    r = g.buscar("Calle Rectoría 6", "L'Armentera", "17472", "Girona", "17")
    assert r.precision == "direccion" and r.codigo_postal == "17472"


def test_lugar_con_el_nombre_del_municipio_no_vale_y_se_usa_el_cp(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Barcelona": respuesta(42.0152, 3.1916, "Barcelona (Bungalows), Carrer de la Cardina, 17130 Torroella de Montgrí, Spain"),
        "17012, España": respuesta(41.98, 2.82, "17012, Spain"),
    })
    r = g.buscar(None, "Barcelona", "17012", "Girona", "17")
    assert (r.precision, r.latitud) == ("municipio", 41.98)


def test_cp_distinto_en_el_mismo_municipio_se_acepta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Carrer Pirineus": respuesta(41.4447, 2.2146, "Carrer dels Pirineus, 08923 Santa Coloma de Gramenet, Spain"),
    })
    r = g.buscar("Carrer Pirineus 52", "Santa Coloma de Gramenet", "08922", "Barcelona", "08")
    assert (r.precision, r.codigo_postal) == ("direccion", "08923")


def test_calle_detras_del_nombre_de_un_comercio(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Travessera de Gràcia 84": respuesta(41.3964, 2.1500, "Super 365, Travessera de Gràcia, 84, 08006 Barcelona, Spain"),
    })
    r = g.buscar("Travessera de Gràcia 84", "Barcelona", "08006", "Barcelona", "08")
    assert (r.precision, r.latitud) == ("direccion", 41.3964)


def test_cp_distinto_pesa_menos_que_la_calle(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Carrer Centre": respuesta(41.36, 2.09, "Carrer del Centre, 10, 08801 L'Hospitalet de Llobregat, Spain"),
    })
    r = g.buscar("Carrer Centre 10", "L'Hospitalet de Llobregat", "08901", "Barcelona", "08")
    assert (r.precision, r.latitud) == ("direccion", 41.36)


def test_se_prueba_la_conjuncion_i_separada(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Carrer Josep Aguilera i Martí": respuesta(41.98, 2.82, "Carrer de Josep Aguilera i Martí, 19, 17003 Girona, Spain"),
    })
    r = g.buscar("Carrer Josep Aguilerai Martí 19", "Girona", "17003", "Girona", "17")
    assert r.precision == "direccion"
    assert g.buscadas[2] == "Carrer Josep Aguilera i Martí 19, Girona, Girona, España"


def test_calle_en_otro_municipio_cercano_no_se_acepta(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {
        "Calle Real": respuesta(28.4615, -16.4133, "Calle Real, 132, 38359 El Sauzal, Spain"),  # otro municipio
        "Tacoronte": respuesta(28.4769, -16.4103, "Tacoronte, Canary Islands, Spain"),
    })
    r = g.buscar("Calle Real 132", "Tacoronte", None, "Santa Cruz de Tenerife", "38")
    assert r.precision == "municipio" and r.latitud == 28.4769


# ------------------------------------------------------------------ CartoCiudad
# Respuestas internas del visor (JSONP) como las devuelve la página al buscar y al pulsar un candidato.
FIND_CENTRE = ('callback({"id":"08101_1","province":"Barcelona","provinceCode":"08","muni":"L\'Hospitalet de Llobregat",'
               '"muniCode":"08101","type":"portal","address":"CENTRE","postalCode":"08901","poblacion":null,'
               '"tip_via":"CALLE","lat":41.3613,"lng":2.0991,"portalNumber":10,"noNumber":false,"extension":null,"state":1})')
CANDIDATOS_REAL = ('callback([{"id":"a1","muni":"Armiñón","type":"portal","address":"KALEA CALLE REAL 32 (Armiñón)",'
                   '"postalCode":"01220","lat":42.72,"lng":-2.87},'
                   '{"id":"t1","muni":"Tacoronte","poblacion":"Agua García","type":"portal",'
                   '"address":"CAMINO REAL 132, Agua García (Tacoronte)","postalCode":"38355","lat":28.47,"lng":-16.39}])')


def test_cartociudad_portal_a_lugar() -> None:
    lugar = _lugar_cartociudad(_jsonp(FIND_CENTRE))
    assert lugar == {"lat": 41.3613, "lon": 2.0991,
                     "direccion": "CALLE CENTRE 10, 08901 L'Hospitalet de Llobregat, Spain",
                     "address": {"postcode": "08901", "city": "L'Hospitalet de Llobregat"}}
    # Las validaciones del geocodificador lo entienden.
    assert not _es_solo_cp(lugar) and _misma_calle("Carrer del Centre 10", lugar)


def test_cartociudad_sin_calle_a_lugar() -> None:
    municipio = {"id": "m", "muni": "Tacoronte", "type": "Municipio", "address": "Tacoronte",
                 "postalCode": None, "lat": 28.47, "lng": -16.41}
    assert _lugar_cartociudad(municipio)["direccion"] == "Tacoronte, Spain"
    cp = {"id": "c", "muni": "Girona", "type": "codpost", "address": "17003", "postalCode": "17003", "lat": 41.9, "lng": 2.8}
    lugar = _lugar_cartociudad(cp)
    assert lugar["direccion"] == "17003 Girona, Spain"
    # No vale como dirección (es el municipio entero), sí como localidad.
    assert _es_solo_municipio(lugar, "Girona") and _es_localidad(lugar, "Girona", "17003")
    assert _lugar_cartociudad({"lat": None, "lng": None}) is None


def test_cartociudad_elige_el_candidato_del_municipio() -> None:
    candidatos = _jsonp(CANDIDATOS_REAL)
    assert _elegir_candidato(candidatos, "Tacoronte")["id"] == "t1"  # no el primero (Álava)
    assert _elegir_candidato(candidatos, "Girona") is None  # ninguno es de Girona: no se acepta otro
    assert _elegir_candidato(candidatos, None)["id"] == "a1"  # sin municipio, el primero
    assert _elegir_candidato([], "Tacoronte") is None


def test_cache_por_municipio(tmp_path) -> None:
    ruta = tmp_path / "cache.json"
    nuevo = _lugar_cartociudad(_jsonp(CANDIDATOS_REAL)[1])
    ruta.write_text(json.dumps({"cartociudad|search|real 132, tacoronte, españa|tacoronte": [nuevo]}), encoding="utf-8")
    g = Geocodificador(ruta, activo=False)
    assert g._consultar("Real 132, Tacoronte, España", municipio="Tacoronte") == [nuevo]
    assert g._consultar("Real 132, Tacoronte, España") is None  # sin municipio: otra clave


def test_se_prueba_la_calle_sin_tipo_de_via(tmp_path) -> None:
    g = geocodificador_falso(tmp_path, {})
    g.buscar("Calle Real 132", "Tacoronte", None, "Santa Cruz de Tenerife", "38")
    assert "Real 132, Tacoronte, España" in g.buscadas
    g.buscadas.clear()
    g.buscar("Carrer dels Pirineus 52", "Barcelona", None, "Barcelona", "08")
    assert "Pirineus 52, Barcelona, España" in g.buscadas
    g.buscadas.clear()
    g.buscar("Sant Joan 3", "Barcelona", None, "Barcelona", "08")  # 'Sant' no es un tipo de vía
    assert not any(t.startswith("Joan") for t in g.buscadas)


def test_cp_es_el_del_portal_y_solo_si_se_encuentra_la_calle() -> None:
    from app.aplicacion.extractores import get_extractor
    from app.aplicacion.puertos import Coordenadas
    from app.dominio import normalizacion as comun
    from app.dominio.informe import PipelineReport

    resultados = [Coordenadas(41.36, 2.10, "08901", "direccion"),
                  Coordenadas(41.35, 2.11, "08902", "municipio")]

    class Falso:
        def geocodificar(self, *a):
            return resultados.pop(0)

    extractor = get_extractor("catalunya", Falso())
    inc = comun.Incidencias(PipelineReport("catalunya", "x"), "1")
    assert extractor.geolocalizar(inc, "Carrer Centre 10", "L'Hospitalet de Llobregat", "08901", "08") == (41.36, 2.10, "08901")
    # Solo el municipio: el CP sería el de su centro, no se usa.
    assert extractor.geolocalizar(inc, "Carrer X 1", "L'Hospitalet de Llobregat", None, "08") == (41.35, 2.11, None)
