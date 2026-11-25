"""Extractor CAN con registros reales + 1 erróneo añadido (ERE2099CA99999, sin nombre). Mapping: docs/mappings/mapping_CAN.docx"""

import pytest
from sqlalchemy import select

from app.composicion import cargar
from app.infraestructura.persistencia.modelos import Entidad
from conftest import FIXTURES


@pytest.fixture
def carga(sesion):
    informe = cargar(sesion, "canarias", FIXTURES / "canarias.json")
    entidades = {e.source_id: e for e in sesion.scalars(select(Entidad))}
    return informe, entidades


def incidencias(informe, source_id):
    return [(i.severidad, i.campo) for i in informe.incidencias if i.source_id == source_id]


def test_informe_cuadra(carga) -> None:
    informe, entidades = carga
    # 8 filas: 1 duplicada (ERE2021TF00082 aparece 2 veces) y 1 sin nombre.
    assert (informe.total, informe.correctos, informe.erroneos, informe.duplicados) == (8, 6, 1, 1)
    assert len(entidades) == 6


def test_duplicados_se_fusionan(carga) -> None:
    informe, e = carga
    fusionada = e["ERE2021TF00082"]
    assert fusionada.descripcion == ("Protección Del Medio Ambiente Y Defensa Del Medio Rural; "
                                     "Cooperación Y Solidaridad Internacional")
    assert ("aviso", "duplicado") in incidencias(informe, "ERE2021TF00082")


@pytest.mark.parametrize("source_id, ambito", [
    ("ERE1986CA00001", "DISCAPACIDAD"),               # área 03
    ("ERE1986CA00002", "DISCAPACIDAD"),               # área 07 Centros Ocupacionales
    ("ERE2006CA00012", "MIGRACION"),                  # área 08, subárea D
    ("ERE1997CA00001", "INFANCIA_Y_JUVENTUD"),        # área 01
    ("ERE2021TF00082", "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"),  # área 09
])
def test_ambito(carga, source_id, ambito) -> None:
    _, e = carga
    assert e[source_id].ambito == ambito


def test_direccion_sin_repeticiones(carga) -> None:
    informe, e = carga
    # 'Avda' + 'Avenida De Escaleritas 64' + '64' + '1'
    assert e["ERE1986CA00002"].direccion == "Avenida De Escaleritas, 64, 1"
    assert ("reparado", "direccion") in incidencias(informe, "ERE1986CA00002")


def test_url_y_telefono(carga) -> None:
    informe, e = carga
    adepsi = e["ERE1986CA00001"]
    assert adepsi.url == "https://www.adepsi.org"
    assert adepsi.contacto == "928414484"  # sin el prefijo (34)
    assert ("reparado", "url") in incidencias(informe, "ERE1986CA00001")


def test_municipio_con_articulo_pospuesto(carga) -> None:
    _, e = carga
    assert e["ERE1986CA00001"].localidad_nombre == "Las Palmas de Gran Canaria"
    assert isinstance(e["ERE1986CA00001"].localidad_codigo, int)  # autogenerado por el almacén


def test_provincia_desconocida_se_deduce_pero_el_municipio_no(carga) -> None:
    informe, e = carga
    entidad = e["ERE2005CA00017"]
    # El prefijo del código de municipio sí indica la provincia (35)...
    assert ("reparado", "provincia") in incidencias(informe, "ERE2005CA00017")
    # ...pero el código no es el del INE, así que el nombre del municipio no se puede deducir.
    assert entidad.localidad is None
    assert ("aviso", "localidad") in incidencias(informe, "ERE2005CA00017")


def test_municipio_normalizado_con_nombre_oficial_ine(carga) -> None:
    _, e = carga
    # El código de la fuente (35001) NO es el INE (35001 = Agaete): se busca por nombre.
    assert e["ERE1986CA00001"].localidad_nombre == "Las Palmas de Gran Canaria"


def test_sede_fuera_de_canarias_se_mantiene_con_aviso(carga) -> None:
    informe, e = carga
    assert e["ERE1997CA00001"].provincia_nombre == "Madrid"
    assert ("aviso", "provincia") in incidencias(informe, "ERE1997CA00001")


def test_sin_nombre_es_error(carga) -> None:
    informe, e = carga
    assert "ERE2099CA99999" not in e
    assert ("error", "nombre") in incidencias(informe, "ERE2099CA99999")


def test_sin_red_no_hay_coordenadas_y_se_avisa(carga) -> None:
    informe, e = carga
    assert e["ERE1986CA00001"].latitud is None
    assert ("aviso", "coordenadas") in incidencias(informe, "ERE1986CA00001")
