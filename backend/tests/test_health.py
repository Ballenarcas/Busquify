from fastapi.testclient import TestClient

import pytest

from app import api_busqueda, api_carga


@pytest.mark.parametrize("api", [api_busqueda, api_carga])
def test_health(api) -> None:
    with TestClient(api.app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "ok"
