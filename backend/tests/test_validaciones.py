"""Validaciones 11-13: coordenadas por comunidad, teléfono/email y avisos por carga."""

import json

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.etl.pipeline import run_pipeline
from app.etl.transform import build_entidad

_CV = {
    "WKT": "POINT (724558 4371330)", "id": "1491", "ni_centro": "11119",
    "tipo_centro": "VIVIENDAS TUTELADAS", "nombre": "Accem - V.T. colect. desfavorecidos Cuenca",
    "domici": "C/ Cuenca, nº 89, planta 1ª pta. 2", "cod_ine_mun": "46250",
    "provincia": "València/Valencia", "municipio": "València",
    "sector": "POBLACIÓN EN GENERAL Y COLECTIVOS SOCIALMENTE DESFAVORECIDOS",
    "email": "agomezc@accem.es", "telefono": "963496977",
    "x_25830": "724558", "y_25830": "4371330",
}


def _canarias(**extra) -> dict:
    row = {
        "nif": "G38640769", "denominacion": "Asociacion De Mayores Viñatigos Centenarios",
        "numero_registro": "ERE2003CA00013", "direccion_tipo_via": "Calle",
        "direccion_nombre_via": "Real", "direccion_numero": "132",
        "direccion_provincia_id": "38", "direccion_provincia_nombre": "Santa Cruz de Tenerife",
        "direccion_municipio_id": "38430", "direccion_municipio_nombre": "Tacoronte",
        "telefono_1": "(34)922584030", "telefono_2": "_U", "pagina_web": "_U",
        "area_nombre": "Tercera Edad",
    }
    row.update(extra)
    return row


# 11. Coordenadas -------------------------------------------------------------------------


def test_coordenadas_fuera_de_la_comunidad_son_error() -> None:
    row = {**_CV, "WKT": "POINT (9999999 9999999)", "x_25830": "9999999", "y_25830": "9999999"}

    _, incidencias = build_entidad("valenciana", row, 1)

    assert any(i.campo == "coordenadas" and i.severidad == "error" for i in incidencias)


def test_utm_intercambiadas_se_reparan() -> None:
    row = {**_CV, "x_25830": "4371330", "y_25830": "724558"}

    entidad, incidencias = build_entidad("valenciana", row, 1)

    assert 39.4 < entidad["latitud"] < 39.5 and -0.4 < entidad["longitud"] < -0.3
    assert any("intercambiadas" in i.mensaje and i.severidad == "reparado" for i in incidencias)


def test_lat_lon_intercambiadas_se_reparan() -> None:
    entidad, incidencias = build_entidad(
        "canarias", _canarias(latitud="-16.4133", longitud="28.4615"), 1
    )

    assert (entidad["latitud"], entidad["longitud"]) == (28.4615, -16.4133)
    assert any("intercambiadas" in i.mensaje and i.severidad == "reparado" for i in incidencias)


# 12. Teléfono y email --------------------------------------------------------------------


def test_telefono_y_email_validos_se_guardan() -> None:
    entidad, incidencias = build_entidad("valenciana", {**_CV, "telefono": "+34 963 49 69 77"}, 1)

    assert entidad["contacto"] == "963496977 / agomezc@accem.es"
    assert not [i for i in incidencias if i.campo == "contacto"]


def test_prefijo_canario_34_entre_parentesis_es_valido() -> None:
    entidad, incidencias = build_entidad("canarias", _canarias(), 1)

    assert entidad["contacto"] == "922584030"
    assert not [i for i in incidencias if i.campo == "contacto"]


def test_telefono_y_email_invalidos_son_aviso_y_no_se_guardan() -> None:
    row = {
        "n_mero_registre": "612", "nom_de_l_entitat": "AssociacióExemple",
        "codi_postal": "08029", "municipi": "Barcelona",
        "tel_fon": "93166", "tel_fon_m_bil": "602300084",
        "correu_electr_nic": "ahcama427@gmailcom",
    }

    entidad, incidencias = build_entidad("catalunya", row, 1)

    assert entidad["contacto"] == "602300084"
    avisos = [i for i in incidencias if i.campo == "contacto"]
    assert len(avisos) == 2 and all(i.severidad == "aviso" for i in avisos)


def test_cp_con_provincia_inexistente_es_aviso_y_se_anula() -> None:
    entidad, incidencias = build_entidad(
        "catalunya",
        {"n_mero_registre": "476", "nom_de_l_entitat": "ADESOX",
         "codi_postal": "99033", "municipi": "Barcelona"},
        1,
    )

    assert entidad["codigo_postal"] is None
    assert any(i.campo == "codigo_postal" and i.severidad == "aviso" for i in incidencias)


# 13. Aviso de CP una vez por carga --------------------------------------------------------


def test_aviso_sin_codigo_postal_una_vez_por_carga(tmp_path) -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    path = tmp_path / "canarias.json"
    path.write_text(
        json.dumps([_canarias(numero_registro=f"ERE{n}", denominacion=f"ONG {n}") for n in range(3)]),
        encoding="utf-8",
    )

    report = run_pipeline(session, "canarias", path)

    avisos_cp = [i for i in report.incidencias if i.campo == "codigo_postal"]
    assert len(avisos_cp) == 1
    assert avisos_cp[0].source_id is None and "3" in avisos_cp[0].mensaje
