import json
import os
import tempfile
from pathlib import Path

import pytest

TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="busquify-tests-"))
RAIZ = Path(__file__).resolve().parents[2]
os.environ["DATABASE_URL"] = f"sqlite:///{(TEST_DB_DIR / 'test.db').as_posix()}"
os.environ["GEOCODER_CACHE"] = str(TEST_DB_DIR / "geocache.json")
# Los tests escriben datasets en tmp_path: los wrappers deben poder servirlos.
os.environ["WRAPPER_ROOTS"] = json.dumps(
    [str(RAIZ / "data" / "raw"), str(RAIZ / "demo"), tempfile.gettempdir()]
)


@pytest.fixture(autouse=True)
def servicios_en_proceso(monkeypatch):
    """Los extractores y el conversor hablan HTTP con las apps FastAPI reales, en proceso."""

    from fastapi.testclient import TestClient

    from app import conversor
    from app.etl.extractors import base
    from app.geo import coordinates
    from app.wrappers import canarias, catalunya, valenciana

    apps = {"canarias": canarias.app, "catalunya": catalunya.app, "valenciana": valenciana.app}
    monkeypatch.setattr(base, "cliente_wrapper", lambda fuente: TestClient(apps[fuente]))
    monkeypatch.setattr(coordinates, "cliente_conversor", lambda: TestClient(conversor.app))
    yield
