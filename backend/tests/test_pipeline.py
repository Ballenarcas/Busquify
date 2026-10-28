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
            "cif": "G12345678",
            "domicilio": "Calle Mayor 1",
            "municipio": "Las Palmas",
            "codigo_postal": "3500",
            "latitud": "28.123",
            "longitud": "-15.43",
        },
        {
            "cif": "G00000000",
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
    assert any(item.campo == "cp" for item in report.incidencias)
    assert any(item.campo == "nombre" for item in report.incidencias)

    entidad = session.scalar(select(Entidad))
    assert entidad is not None
    assert entidad.nombre == "ONG de Prueba"
    assert entidad.cp == "03500"
    assert entidad.comunidad == "Canarias"
    assert entidad.latitud == 28.123
