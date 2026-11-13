"""Regresiones de los errores detectados en la revisión de la Entrega 1.

Las cabeceras son las reales de cada fuente (``data/raw/``): Canarias JSON,
Catalunya XML (registre_ongd / exportación Socrata) y Comunitat Valenciana CSV.
"""

import json

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.etl.extractors.formats import read_records
from app.etl.pipeline import run_pipeline
from app.etl.transform import build_entidad
from app.models import Entidad


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def _canarias(numero_registro: str, denominacion: str, **extra) -> dict:
    row = {
        "nif": "G38640769",
        "denominacion": denominacion,
        "numero_registro": numero_registro,
        "direccion_tipo_via": "Calle",
        "direccion_nombre_via": "Real",
        "direccion_numero": "132",
        "direccion_complemento": "_U",
        "direccion_provincia_id": "38",
        "direccion_provincia_nombre": "Santa Cruz de Tenerife",
        "direccion_municipio_id": "38430",
        "direccion_municipio_nombre": "Tacoronte",
        "direccion_isla_id": "TF",
        "direccion_isla_nombre": "Tenerife",
        "telefono_1": "(34)922584030",
        "telefono_2": "_U",
        "pagina_web": "_U",
        "area_id": "02",
        "area_nombre": "Tercera Edad",
        "subarea_id": "_U",
        "subarea_nombre": "_U",
    }
    row.update(extra)
    return row


# 1. Registro fantasma en XML Socrata -------------------------------------------------


def test_xml_socrata_no_crea_registro_fantasma(tmp_path) -> None:
    path = tmp_path / "socrata.xml"
    path.write_text(
        """<response><row>
          <row _id="row-1" _position="1"><n_mero_registre>306</n_mero_registre>
            <nom_de_l_entitat>Entitat A</nom_de_l_entitat><codi_postal>08172</codi_postal></row>
          <row _id="row-2" _position="2"><n_mero_registre>307</n_mero_registre>
            <nom_de_l_entitat>Entitat B</nom_de_l_entitat><codi_postal>17003</codi_postal></row>
        </row></response>""",
        encoding="utf-8",
    )

    filas = list(read_records(path, record_tags=("entitat", "row")))

    assert [fila["n_mero_registre"] for fila in filas] == ["306", "307"]


# 2. Provincia y localidad desde el CP reparado -------------------------------------------


def test_provincia_y_localidad_salen_del_cp_reparado() -> None:
    row = {
        "n_mero_registre": "110",
        "nom_de_l_entitat": "AssociacióMatresMundi",
        "codi_postal": "8006",
        "municipi": "Barcelona",
    }

    entidad, incidencias = build_entidad("catalunya", row, 1)

    assert entidad["codigo_postal"] == "08006"
    assert entidad["provincia_codigo"] == "08"
    assert entidad["provincia_nombre"] == "Barcelona"
    assert entidad["localidad_codigo"] == "08-barcelona"
    assert any(i.campo == "codigo_postal" and i.severidad == "reparado" for i in incidencias)


def test_cp_de_otra_provincia_genera_incidencia() -> None:
    row = _canarias("ERE1", "Asociación", codigo_postal="35004")

    entidad, incidencias = build_entidad("canarias", row, 1)

    assert entidad["provincia_codigo"] == "38"
    assert any(i.campo == "provincia" and "35004" in i.mensaje for i in incidencias)


def test_municipio_de_otra_provincia_genera_incidencia() -> None:
    row = _canarias("ERE2021TF00137", "Asmite", direccion_municipio_id="35030")

    _, incidencias = build_entidad("canarias", row, 1)

    assert any(i.campo == "provincia" and "35030" in i.mensaje for i in incidencias)


def test_provincia_desconocida_se_repara_desde_el_municipio() -> None:
    row = _canarias(
        "ERE2003CA00013", "Viñatigos",
        direccion_provincia_id="99", direccion_provincia_nombre="Desconocida",
    )

    entidad, incidencias = build_entidad("canarias", row, 1)

    assert entidad["provincia_codigo"] == "38"
    assert any(i.campo == "provincia" and i.severidad == "reparado" for i in incidencias)


# 3. Duplicados en una misma carga ------------------------------------------------------


def test_duplicado_por_source_id_se_informa_y_se_descarta(tmp_path) -> None:
    session = _session()
    path = tmp_path / "canarias.json"
    path.write_text(
        json.dumps([
            _canarias("ERE2022TF00012", "Afamca", area_nombre="Varios"),
            _canarias("ERE2022TF00012", "Afamca", area_nombre="Mujer"),
        ]),
        encoding="utf-8",
    )

    report = run_pipeline(session, "canarias", path)

    assert (report.total, report.correctos, report.erroneos, report.duplicados) == (2, 1, 1, 1)
    assert any(i.campo == "source_id" and i.severidad == "error" for i in report.incidencias)
    entidad = session.scalar(select(Entidad))
    assert entidad.ambito == "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"  # se conserva la primera


def test_duplicado_probable_por_nombre_y_direccion_es_aviso(tmp_path) -> None:
    session = _session()
    path = tmp_path / "canarias.json"
    path.write_text(
        json.dumps([
            _canarias("ERE1", "Vida Con Salud Asoc Sociocultural"),
            _canarias("ERE2", "VIDA CON SALUD ASOC. SOCIOCULTURAL"),
        ]),
        encoding="utf-8",
    )

    report = run_pipeline(session, "canarias", path)

    assert report.correctos == 2
    assert any(i.campo == "duplicado" and i.severidad == "aviso" for i in report.incidencias)


# 4. Ámbito con rastro --------------------------------------------------------------------


def test_ambito_desconocido_deja_incidencia() -> None:
    entidad, incidencias = build_entidad(
        "canarias", _canarias("1", "ONG", area_nombre="Protección Animal"), 1
    )

    assert entidad["ambito"] == "INCLUSION_SOCIAL"
    assert any(
        i.campo == "ambito" and i.severidad == "reparado" and "Protección Animal" in i.mensaje
        for i in incidencias
    )


def test_ambito_vacio_deja_incidencia() -> None:
    entidad, incidencias = build_entidad("canarias", _canarias("1", "ONG", area_nombre="_U"), 1)

    assert entidad["ambito"] == "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"
    assert any(i.campo == "ambito" and i.severidad == "reparado" for i in incidencias)


# 5. source_id estable --------------------------------------------------------------------

_CV = {
    "WKT": "POINT (724558 4371330)", "id": "1491", "ni_centro": "11119",
    "tipo_centro": "VIVIENDAS TUTELADAS", "nombre": "Accem - V.T. colect. desfavorecidos Cuenca",
    "max": "4", "entidad": "ACCEM", "domici": "C/ Cuenca, nº 89, planta 1ª pta. 2",
    "leyenda": "Entidad Privada", "cod_ine_mun": "46250", "provincia": "València/Valencia",
    "comarca": "València", "municipio": "València",
    "sector": "POBLACIÓN EN GENERAL Y COLECTIVOS SOCIALMENTE DESFAVORECIDOS",
    "clasificacion": "POBLACIÓN EN GENERAL Y COLECTIVOS SOCIALMENTE DESFAVORECIDOS",
    "pobtotal": "790201", "email": "agomezc@accem.es", "telefono": "963496977",
    "f_resolu": "2022-07-15 00:00:00", "x_25830": "724558", "y_25830": "4371330",
}


def test_valenciana_usa_ni_centro_como_source_id() -> None:
    entidad, _ = build_entidad("valenciana", _CV, 1)

    assert entidad["source_id"] == "11119"


def test_sin_identificador_usa_hash_estable_independiente_de_la_fila() -> None:
    sin_id = {k: v for k, v in _CV.items() if k not in {"id", "ni_centro"}}

    a, _ = build_entidad("valenciana", sin_id, 1)
    b, _ = build_entidad("valenciana", sin_id, 99)
    otro, _ = build_entidad("valenciana", {**sin_id, "nombre": "Otro centro"}, 1)

    assert a["source_id"] == b["source_id"]
    assert a["source_id"] != otro["source_id"]
    assert not a["source_id"].startswith("valenciana-")
