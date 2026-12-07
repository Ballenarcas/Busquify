import json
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
# Sin geocodificación no hay CP ni coordenadas: la regla R5 (rechazar si falta un criterio de
# búsqueda) se prueba aparte, en test_criterios_busqueda.py.
os.environ["EXIGIR_CRITERIOS_BUSQUEDA"] = "false"
os.environ["GEOCACHE_PATH"] = (TEST_DB_DIR / "geocode.json").as_posix()
# Ni llamadas a la API de IA: el ámbito de Catalunya queda en el valor por defecto.
os.environ["CLASIFICACION_IA_ACTIVA"] = "false"
os.environ["AMBITOS_CACHE_PATH"] = (TEST_DB_DIR / "ambitos.json").as_posix()

# Registros REALES de cada fuente + registros erróneos añadidos a propósito (ver cada test).
FIXTURES = Path(__file__).parent / "fixtures"
# Los wrappers solo sirven ficheros de carpetas permitidas: las fixtures y los temporales de pytest.
os.environ["WRAPPER_ROOTS"] = json.dumps([FIXTURES.as_posix(), Path(tempfile.gettempdir()).as_posix()])


@pytest.fixture(autouse=True)
def servicios_en_proceso(monkeypatch):
    """Wrappers y conversor son servicios HTTP: en los tests se sirven en el propio proceso.

    Los extractores siguen recibiendo los registros por HTTP desde su wrapper, y los wrappers de
    Canarias y Catalunya piden las coordenadas al conversor por HTTP, pero sin abrir puertos.
    """
    from fastapi.testclient import TestClient

    from app.infraestructura import http
    from app.servicios import conversor
    from app.servicios.wrappers import canarias, catalunya, valenciana

    wrappers = {f: TestClient(m.app) for f, m in
                (("canarias", canarias), ("catalunya", catalunya), ("valenciana", valenciana))}
    cliente_conversor = TestClient(conversor.app)
    monkeypatch.setattr(http, "cliente_wrapper", lambda fuente: wrappers[fuente])
    monkeypatch.setattr(http, "cliente_conversor", lambda: cliente_conversor)
    yield


@pytest.fixture
def sesion():
    """Sesión sobre una base SQLite en memoria, vacía en cada test."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.infraestructura.persistencia import modelos  # noqa: F401 - registra las tablas
    from app.infraestructura.persistencia.db import Base

    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as s:
        yield s


@pytest.fixture
def informe():
    from app.dominio.informe import PipelineReport

    return PipelineReport(fuente="test", fichero="test")
