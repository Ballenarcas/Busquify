"""Extractor CAT con registros reales + 1 erróneo añadido (9999, sin nombre). Mapping: docs/mappings/mapping_CAT.docx"""

import pytest
from sqlalchemy import select

from app.composicion import cargar
from app.infraestructura.persistencia.modelos import Entidad
from conftest import FIXTURES


@pytest.fixture
def carga(sesion):
    informe = cargar(sesion, "catalunya", FIXTURES / "catalunya.xml")
    entidades = {e.source_id: e for e in sesion.scalars(select(Entidad))}
    return informe, entidades


def incidencias(informe, source_id):
    return [(i.severidad, i.campo) for i in informe.incidencias if i.source_id == source_id]


def test_informe_cuadra(carga) -> None:
    informe, entidades = carga
    assert (informe.total, informe.correctos, informe.erroneos, informe.duplicados) == (6, 5, 1, 0)
    assert len(entidades) == 5


def test_ambito_por_defecto_sin_ia(carga) -> None:
    informe, e = carga
    assert {x.ambito for x in e.values()} == {"VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"}
    assert any(i.campo == "ambito" and i.source_id is None for i in informe.incidencias)


def test_municipio_restaurado_con_tabla_ine(carga) -> None:
    informe, e = carga
    assert e["306"].localidad_nombre == "Sant Cugat del Vallès"
    assert ("reparado", "localidad") in incidencias(informe, "306")


def test_cp_con_provincia_inexistente_reparado(carga) -> None:
    informe, e = carga
    # '00800' + Vilanova i la Geltrú (Barcelona) -> '08800'
    assert e["540"].codigo_postal == "08800"
    assert e["540"].provincia_nombre == "Barcelona"
    assert ("reparado", "codigo_postal") in incidencias(informe, "540")


def test_cp_fuera_de_catalunya_se_mantiene_con_aviso(carga) -> None:
    informe, e = carga
    assert e["788"].provincia_nombre == "Madrid"
    assert ("aviso", "codigo_postal") in incidencias(informe, "788")


def test_email_y_web_sin_puntos_reparados(carga) -> None:
    informe, e = carga
    assert e["535"].contacto == "932805516 / 620030453 / laia@1x1microcredit.org"
    assert e["535"].url == "http://www.1x1microcredit.org"
    assert incidencias(informe, "535").count(("reparado", "contacto")) == 1


def test_varios_moviles_en_un_campo(carga) -> None:
    _, e = carga
    assert e["318"].contacto == "937214977 / 650399867 / 629401111 / acciosolidariavalles@gmail.com"


def test_textos_sin_espacios_separados_con_aviso(carga) -> None:
    informe, e = carga
    assert e["318"].nombre == "Acció Solidàriadel Vallès"  # heurística parcial: por eso es aviso
    assert e["318"].direccion == "Mallorca, 2"
    assert ("aviso", "nombre") in incidencias(informe, "318")


def test_descripcion_es_la_naturaleza_juridica(carga) -> None:
    _, e = carga
    assert e["306"].descripcion == "Associació"


def test_sin_nombre_es_error(carga) -> None:
    informe, e = carga
    assert "9999" not in e
    assert ("error", "nombre") in incidencias(informe, "9999")


def test_cp_de_otra_provincia_catalana_se_corrige_con_la_del_municipio() -> None:
    """Quepo (dataset de la demo): municipio Barcelona (INE 08019) con CP '17012', de Girona."""
    from app.aplicacion.extractores.catalunya import CatalunyaExtractor
    from app.dominio import normalizacion as comun
    from app.dominio.informe import PipelineReport

    informe = PipelineReport("catalunya", "test")
    cp = CatalunyaExtractor._codigo_postal("17012", "08019", comun.Incidencias(informe, "324"))
    assert cp == "08012"
    assert [(i.severidad, i.campo) for i in informe.incidencias] == [("reparado", "codigo_postal")]
