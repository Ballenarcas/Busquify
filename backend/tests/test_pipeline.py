import json

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.etl.pipeline import run_pipeline
from app.models import Entidad


def test_canarias_pipeline_repairs_and_loads(tmp_path) -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()

    rows = [
        {
            "denominacion": "ONG de Prueba",
            "numero_registro": "123",
            "domicilio": "Calle Mayor 1",
            "direccion_municipio_nombre": "Las Palmas",
            "direccion_provincia_id": "35",
            "direccion_provincia_nombre": "Las Palmas",
            "codigo_postal": "35004.",
            "latitud": "28.123",
            "longitud": "-15.43",
        },
        {
            "numero_registro": "456",
            "municipio": "Santa Cruz",
        },
    ]
    path = tmp_path / "canarias.json"
    path.write_text(json.dumps(rows), encoding="utf-8")

    report = run_pipeline(session, "canarias", path)

    assert report.total == 2
    assert report.correctos == 1
    assert report.erroneos == 1
    assert report.reparados == 1
    assert any(
        item.campo == "codigo_postal" and item.severidad == "reparado"
        for item in report.incidencias
    )
    assert any(
        item.campo == "nombre" and item.severidad == "error" for item in report.incidencias
    )

    entidad = session.scalar(select(Entidad))
    assert entidad is not None
    assert entidad.nombre == "ONG de Prueba"
    assert entidad.cod_entidad == "123"
    assert entidad.codigo_postal == "35004"
    assert entidad.localidad.codigo == "35-las_palmas"
    assert entidad.localidad.provincia.codigo == "35"
    assert entidad.localidad.provincia.nombre == "Las Palmas"
    assert entidad.latitud == 28.123


def test_pipeline_es_idempotente_por_clave_natural(tmp_path) -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()

    path = tmp_path / "canarias.json"
    path.write_text(
        json.dumps([{"numero_registro": "123", "denominacion": "ONG"}]),
        encoding="utf-8",
    )

    run_pipeline(session, "canarias", path)
    report = run_pipeline(session, "canarias", path)

    assert report.total == 1
    assert len(session.scalars(select(Entidad)).all()) == 1
