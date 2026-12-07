"""Geocodificador (scraper Selenium de CartoCiudad): caché persistente, lectura de la web y descarte
de resultados incoherentes. Sin red ni navegador: se simula lo que devolvería la web."""

import json
import re

from app.servicios.conversor.geocodificador import (
    Geocodificador, _candidato_visor, _coordenadas_globo, _elegir_candidato, _en_espana, _es_localidad,
    _es_solo_cp, _es_solo_municipio, _interpretar, _lugar_visor, _misma_calle)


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
    ruta.write_text(json.dumps({"visor|search|carrer de prova 1, valència": respuesta(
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
    ruta.write_text(json.dumps({"visor|search|prova 1|valència": bueno, "search|prova 1": bueno,
                                "cartociudad|search|prova 1|valència": bueno,  # scraper antiguo (red)
                                "reverse|39.000000,-0.500000": bueno[0], "reverse|39.460000,-0.390000": malo,
                                "reverse|39.100000,-0.500000": None}), encoding="utf-8")
    g = Geocodificador(ruta, activo=False)
    assert set(g._cache) == {"visor|search|prova 1|valència", "reverse|39.000000,-0.500000",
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


# ------------------------------------------------------------------ visor de CartoCiudad
# Lo que muestra la pantalla del visor: candidatos del autocompletado (id, texto del span, texto del li)
# y el globo del mapa con las coordenadas.
def test_visor_lee_los_candidatos() -> None:
    calle = _candidato_visor("05.38.038_380380010003", "CALLE HERO 19, Santa Cruz de Tenerife",
                             "CALLE HERO 19, Santa Cruz de Tenerife")
    assert (calle["tipo"], calle["calle"], calle["muni"]) == ("callejero", "CALLE HERO 19", "Santa Cruz de Tenerife")
    barrio = _candidato_visor("1", "CALLE ALDAIA, Barri de Porta (Quart de Poblet)",
                              "CALLE ALDAIA, Barri de Porta (Quart de Poblet)")
    assert (barrio["calle"], barrio["muni"]) == ("CALLE ALDAIA", "Quart de Poblet")
    muni = _candidato_visor("38043", "Tacoronte, Santa Cruz de Tenerife",
                            "Tacoronte, Santa Cruz de Tenerife (Municipio)")
    assert (muni["tipo"], muni["muni"]) == ("municipio", "Tacoronte")
    assert _candidato_visor("8031", "08031", "08031")["tipo"] == "codpost"
    comillas = _candidato_visor("2", 'CALLE CENTRE 10, L"Hospitalet de Llobregat', 'CALLE CENTRE 10, L"Hospitalet de Llobregat')
    assert comillas["muni"] == "L'Hospitalet de Llobregat"
    assert _candidato_visor("SEIG_C_1", "ÓPTICA [CALLE VILLALBA HERVAS 19], Santa Cruz de Tenerife", "x") is None


def test_visor_lee_las_coordenadas_del_globo() -> None:
    texto = ('Dirección aproximada' + chr(10) + 'CALLE CENTRE 10, L"HOSPITALET DE LLOBREGAT, BARCELONA'
             + chr(10) * 3 + 'Lon: 2.099139' + chr(10) + 'Lat: 41.361280')
    assert _coordenadas_globo(texto) == (41.36128, 2.099139)
    assert _coordenadas_globo("CALLE SAURI 39") is None


def test_visor_a_lugar() -> None:
    calle = _candidato_visor("1", "CALLE CENTRE 10, L'Hospitalet de Llobregat", "CALLE CENTRE 10, L'Hospitalet de Llobregat")
    lugar = _lugar_visor(calle, 41.3613, 2.0991)
    assert lugar["direccion"] == "CALLE CENTRE 10, L'Hospitalet de Llobregat, Spain"
    assert lugar["address"] == {"postcode": None, "city": "L'Hospitalet de Llobregat"}
    assert not _es_solo_cp(lugar) and _misma_calle("Carrer del Centre 10", lugar)
    muni = _lugar_visor(_candidato_visor("m", "Tacoronte, Santa Cruz de Tenerife", "Tacoronte, Santa Cruz de Tenerife (Municipio)"),
                        28.47, -16.41)
    assert muni["direccion"] == "Tacoronte, Spain"
    assert _es_solo_municipio(muni, "Tacoronte") and _es_localidad(muni, "Tacoronte", None)
    cp = _lugar_visor(_candidato_visor("c", "17003", "17003"), 41.9, 2.8)
    assert cp["direccion"] == "17003, Spain" and _es_localidad(cp, "Girona", "17003")


def test_visor_elige_el_candidato_del_municipio() -> None:
    candidatos = [_candidato_visor("a1", "KALEA CALLE REAL 32 (Armiñón)", "KALEA CALLE REAL 32 (Armiñón)"),
                  _candidato_visor("t1", "CAMINO REAL 132, Agua García (Tacoronte)", "CAMINO REAL 132, Agua García (Tacoronte)")]
    assert _elegir_candidato(candidatos, "Tacoronte")["id"] == "t1"  # no el primero (Álava)
    assert _elegir_candidato(candidatos, "Girona") is None  # ninguno es de Girona: no se acepta otro
    assert _elegir_candidato(candidatos, None)["id"] == "a1"  # sin municipio, el primero
    assert _elegir_candidato([], "Tacoronte") is None
    portales = [_candidato_visor(i, f"CALLE CENTRE {n}, Barcelona", f"CALLE CENTRE {n}, Barcelona")
                for i, n in (("p11", 11), ("p10", 10))]
    assert _elegir_candidato(portales, "Barcelona", "Carrer Centre 10, Barcelona")["id"] == "p10"


def test_cp_de_la_calle_por_inversa(tmp_path) -> None:
    """El visor no muestra el CP: el de una calle sale de la inversa (gps-coordinates.net, en caché)."""
    ruta = tmp_path / "cache.json"
    calle = _lugar_visor(_candidato_visor("t1", "CAMINO REAL 132, Agua García (Tacoronte)",
                                          "CAMINO REAL 132, Agua García (Tacoronte)"), 28.47, -16.39)
    inversa = {"lat": 28.47, "lon": -16.39, "direccion": "Camino Real, 132, 38355 Tacoronte, Spain",
               "address": {"postcode": "38355", "city": "Tacoronte"}}
    ruta.write_text(json.dumps({"visor|search|real 132, tacoronte, españa|tacoronte": [calle],
                                "reverse|28.470000,-16.390000": inversa}), encoding="utf-8")
    g = Geocodificador(ruta, activo=False)
    lugar = g._consultar("Real 132, Tacoronte, España", municipio="Tacoronte")[0]
    assert lugar["address"]["postcode"] == "38355"
    assert lugar["direccion"] == "CAMINO REAL 132, 38355 Tacoronte, Spain"
    assert g._consultar("Real 132, Tacoronte, España") is None  # sin municipio: otra clave
    assert g._cache["visor|search|real 132, tacoronte, españa|tacoronte"][0]["address"]["postcode"] is None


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
