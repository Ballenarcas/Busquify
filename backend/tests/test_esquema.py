import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import sessionmaker

from app.db import Base
from app.etl.loader import upsert_entidad
from app.etl.transform import build_entidad
from app.models import Entidad, Localidad


def _session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)()


def test_municipio_con_varios_cp_es_una_sola_localidad() -> None:
    session = _session()
    for registro, cp in (("264", "08901"), ("265", "08902")):
        entidad, _ = build_entidad(
            "catalunya",
            {"n_mero_registre": registro, "nom_de_l_entitat": f"E{registro}",
             "codi_postal": cp, "municipi": "HospitaletdeLlobregat(L')"},
            1,
        )
        upsert_entidad(session, entidad)

    assert session.scalar(select(func.count()).select_from(Localidad)) == 1
    localidad = session.scalar(select(Localidad))
    assert localidad.provincia.codigo == "08"


def test_ambito_fuera_de_la_enumeracion_se_rechaza() -> None:
    session = _session()
    session.add(Entidad(fuente="x", source_id="1", nombre="E", ambito="OTRO"))

    with pytest.raises((IntegrityError, StatementError, LookupError)):
        session.flush()
