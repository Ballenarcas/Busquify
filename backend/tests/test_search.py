from fastapi.testclient import TestClient

from app.api_busqueda import app


def test_search_without_data_returns_empty_page() -> None:
    with TestClient(app) as client:
        response = client.get("/api/search")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 0
    assert payload["items"] == []
    assert payload["page"] == 1


def test_search_rejects_invalid_bbox() -> None:
    with TestClient(app) as client:
        response = client.get("/api/search", params={"bbox": "1,2,3"})
    assert response.status_code == 400
