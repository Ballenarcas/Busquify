"""Pipeline completo: idempotencia de las recargas, historial y API de carga."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.composicion import cargar
from app.api_carga import app
from app.infraestructura.persistencia.modelos import CargaEjecucion, Entidad, Localidad, Provincia
from conftest import FIXTURES

FICHEROS = {"canarias": "canarias.json", "catalunya": "catalunya.xml", "valenciana": "valenciana.csv"}


@pytest.mark.parametrize("fuente", FICHEROS)
def test_recargar_no_duplica(sesion, fuente) -> None:
    primera = cargar(sesion, fuente, FIXTURES / FICHEROS[fuente])
    cargar(sesion, fuente, FIXTURES / FICHEROS[fuente])
    total = sesion.scalar(select(func.count()).select_from(Entidad))
    assert total == primera.correctos  # upsert por (fuente, source_id)


@pytest.mark.parametrize("fuente", FICHEROS)
def test_codigos_estables_al_recargar(sesion, fuente) -> None:
    """Los códigos autogenerados no cambian al recargar: la entidad se reconoce por (fuente, source_id)."""
    def codigos():
        return {e.source_id: (e.cod_entidad, e.localidad_codigo, e.provincia_codigo)
                for e in sesion.scalars(select(Entidad))}

    cargar(sesion, fuente, FIXTURES / FICHEROS[fuente])
    antes = codigos()
    cargar(sesion, fuente, FIXTURES / FICHEROS[fuente])
    assert codigos() == antes


def test_codigos_autogenerados_en_el_almacen(sesion) -> None:
    for fuente, fichero in FICHEROS.items():
        cargar(sesion, fuente, FIXTURES / fichero)
    entidades = list(sesion.scalars(select(Entidad)))
    # cod_entidad: entero autogenerado, único, distinto del identificador de la fuente.
    assert all(isinstance(e.cod_entidad, int) for e in entidades)
    assert len({e.cod_entidad for e in entidades}) == len(entidades)
    # Provincias: una fila por nombre, con código autogenerado.
    provincias = list(sesion.scalars(select(Provincia)))
    assert len({p.nombre for p in provincias}) == len(provincias)
    assert all(isinstance(p.codigo, int) for p in provincias)


def test_entidades_del_mismo_municipio_comparten_localidad(sesion) -> None:
    cargar(sesion, "canarias", FIXTURES / "canarias.json")
    palmas = [e for e in sesion.scalars(select(Entidad)) if e.localidad_nombre == "Las Palmas de Gran Canaria"]
    assert len(palmas) >= 2
    assert len({e.localidad_codigo for e in palmas}) == 1
    localidad = sesion.get(Localidad, palmas[0].localidad_codigo)
    assert localidad.provincia.nombre == "Las Palmas"  # Localidad -> Provincia


def test_misma_provincia_desde_dos_fuentes_es_una_sola(sesion) -> None:
    # Canarias y Catalunya tienen una entidad con sede en Madrid.
    cargar(sesion, "canarias", FIXTURES / "canarias.json")
    cargar(sesion, "catalunya", FIXTURES / "catalunya.xml")
    madrid = list(sesion.scalars(select(Provincia).where(Provincia.nombre == "Madrid")))
    assert len(madrid) == 1
    localidades = list(sesion.scalars(select(Localidad).where(Localidad.nombre == "Madrid")))
    assert len(localidades) == 1


def test_historial_de_cargas(sesion) -> None:
    informe = cargar(sesion, "canarias", FIXTURES / "canarias.json")
    carga = sesion.get(CargaEjecucion, informe.ejecucion_id)
    assert carga.estado == "completada"
    assert (carga.total, carga.correctos, carga.erroneos, carga.duplicados) == (8, 6, 1, 1)


def test_fichero_ilegible_marca_la_carga_como_fallida(sesion, tmp_path) -> None:
    roto = tmp_path / "roto.xml"
    roto.write_text("<registre_ongd><entitat>", encoding="utf-8")
    informe = cargar(sesion, "catalunya", roto)
    assert sesion.get(CargaEjecucion, informe.ejecucion_id).estado == "fallida"
    assert any(i.severidad == "error" for i in informe.incidencias)


def test_api_de_carga() -> None:
    with TestClient(app) as client, open(FIXTURES / "valenciana.csv", "rb") as f:
        respuesta = client.post("/api/load/valenciana", files={"file": ("valenciana.csv", f, "text/csv")})
        historial = client.get("/api/load/runs").json()
    assert respuesta.status_code == 200
    cuerpo = respuesta.json()
    assert (cuerpo["total"], cuerpo["correctos"], cuerpo["erroneos"], cuerpo["duplicados"]) == (7, 5, 2, 0)
    assert historial[0]["duplicados"] == 0


@pytest.fixture(autouse=True)
def vaciar_base_de_la_app():
    """test_api_de_carga escribe en la base de la app: se vacía para no afectar a test_search."""
    yield
    from sqlalchemy import delete

    from app.infraestructura.persistencia.db import SessionLocal

    with SessionLocal() as s:
        s.execute(delete(Entidad))
        s.commit()


def test_ambito_fuera_de_los_12_valores_se_rechaza_en_la_base(sesion) -> None:
    import pytest
    from sqlalchemy.exc import IntegrityError, StatementError

    from app.infraestructura.persistencia.modelos import Entidad

    sesion.add(Entidad(fuente="test", source_id="1", nombre="E", ambito="OTRO"))
    with pytest.raises((IntegrityError, StatementError, LookupError)):
        sesion.flush()
