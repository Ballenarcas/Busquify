"""Extractor CV con registros reales + 3 erróneos añadidos (ids 90001-90003). Mapping: docs/mappings/mapping_CV.docx"""

import pytest
from sqlalchemy import select

from app.composicion import cargar
from app.infraestructura.persistencia.modelos import Entidad
from conftest import FIXTURES


@pytest.fixture
def carga(sesion):
    informe = cargar(sesion, "valenciana", FIXTURES / "valenciana.csv")
    entidades = {e.source_id: e for e in sesion.scalars(select(Entidad))}
    return informe, entidades


def incidencias(informe, source_id):
    return [(i.severidad, i.campo) for i in informe.incidencias if i.source_id == source_id]


def test_informe_cuadra(carga) -> None:
    informe, entidades = carga
    assert (informe.total, informe.correctos, informe.erroneos, informe.duplicados) == (7, 5, 2, 0)
    assert informe.total == informe.correctos + informe.erroneos + informe.duplicados
    assert len(entidades) == informe.correctos


def test_mapping_basico(carga) -> None:
    _, e = carga
    centro = e["1"]
    assert centro.nombre == 'CENTRO CIVICO-SOCIAL "VIRGEN DEL PILAR"'
    assert centro.direccion == "PZA.DE LA IGLESIA, 2"
    assert (centro.localidad_nombre, centro.provincia_nombre) == ("Los Montesinos", "Alicante/Alacant")
    assert centro.descripcion == "CENTROS SOCIALES. Titular: AYUNTAMIENTO DE LOS MONTESINOS"
    assert centro.url is None


def test_coordenadas_utm_a_wgs84(carga) -> None:
    _, e = carga
    # POINT (698055 4211247) en EPSG:25830 -> Los Montesinos (Alicante)
    assert e["1"].latitud == pytest.approx(38.0273, abs=1e-3)
    assert e["1"].longitud == pytest.approx(-0.7435, abs=1e-3)


@pytest.mark.parametrize("source_id, ambito", [
    ("1", "CULTURA_Y_DESARROLLO_COMUNITARIO"),  # CENTROS SOCIALES + población en general
    ("3", "MAYORES"),
    ("454", "SALUD_MENTAL"),                    # CEEM con sector discapacidad: prevalece el tipo de centro
    ("1135", "SALUD_MENTAL"),
])
def test_ambito(carga, source_id, ambito) -> None:
    _, e = carga
    assert e[source_id].ambito == ambito


def test_tipo_de_centro_que_contradice_el_sector_avisa(carga) -> None:
    informe, _ = carga
    assert ("aviso", "ambito") in incidencias(informe, "454")


def test_email_de_relleno_descartado(carga) -> None:
    informe, e = carga
    assert e["1"].contacto == "966721087"
    assert ("aviso", "contacto") in incidencias(informe, "1")


def test_email_reparado(carga) -> None:
    informe, e = carga
    assert "buendiaresidencia@hotmail.com" in e["1135"].contacto
    assert ("reparado", "contacto") in incidencias(informe, "1135")
    assert informe.reparados == 2  # 1135 (email) y 90003 (coordenadas del WKT)


def test_sin_nombre_es_error(carga) -> None:
    informe, e = carga
    assert "90001" not in e
    assert ("error", "nombre") in incidencias(informe, "90001")


def test_municipio_fuera_de_la_comunitat_es_error(carga) -> None:
    informe, e = carga
    assert "90002" not in e
    assert ("error", "provincia") in incidencias(informe, "90002")


def test_coordenadas_desde_wkt_y_telefonos_pegados(carga) -> None:
    informe, e = carga
    assert e["90003"].latitud is not None
    assert ("reparado", "coordenadas") in incidencias(informe, "90003")
    assert e["90003"].contacto == "963000000 / 963000001"


def test_sin_red_no_hay_cp_y_se_avisa(carga) -> None:
    informe, e = carga
    assert e["1"].codigo_postal is None
    assert ("aviso", "codigo_postal") in incidencias(informe, "1")
