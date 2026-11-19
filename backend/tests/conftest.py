import os
import tempfile
from pathlib import Path

import pytest

TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="busquify-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(TEST_DB_DIR / 'test.db').as_posix()}"
# Sin datasets en data/raw: el arranque de la app no carga nada en la base de los tests.
os.environ["RAW_DATA_DIR"] = (TEST_DB_DIR / "raw").as_posix()
# Los tests no abren el navegador del scraper de geocodificación y usan una caché vacía propia.
os.environ["GEOCODIFICACION_ACTIVA"] = "false"
os.environ["GEOCACHE_PATH"] = (TEST_DB_DIR / "geocode.json").as_posix()
# Ni llamadas a la API de IA: el ámbito de Catalunya queda en el valor por defecto.
os.environ["CLASIFICACION_IA_ACTIVA"] = "false"
os.environ["AMBITOS_CACHE_PATH"] = (TEST_DB_DIR / "ambitos.json").as_posix()

# Registros REALES de cada fuente + registros erróneos añadidos a propósito (ver cada test).
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def sesion():
    """Sesión sobre una base SQLite en memoria, vacía en cada test."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db import Base

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as s:
        yield s


@pytest.fixture
def informe():
    from app.etl.report import PipelineReport

    return PipelineReport(fuente="test", fichero="test")
