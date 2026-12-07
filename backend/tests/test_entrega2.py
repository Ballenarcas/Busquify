"""Entrega 2: carga de las fuentes seleccionadas, borrado del almacén y búsqueda sin tildes.

La API de carga y la de búsqueda son servicios distintos que comparten el almacén.
"""

import shutil

from fastapi.testclient import TestClient

from app.config import get_settings
from app.servicios.wrappers import DATASETS
from app import api_busqueda, api_carga
from conftest import FIXTURES

FIXTURE_DE = {"canarias": "canarias.json", "catalunya": "catalunya.xml", "valenciana": "valenciana.csv"}


def _preparar_datasets(*fuentes: str) -> None:
    raw = get_settings().raw_data_dir
    for fuente in fuentes:
        destino = raw / DATASETS[fuente]
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(FIXTURES / FIXTURE_DE[fuente], destino)


def _quitar_datasets(*fuentes: str) -> None:
    for fuente in fuentes:
        (get_settings().raw_data_dir / DATASETS[fuente]).unlink(missing_ok=True)


def test_cargar_fuentes_seleccionadas_y_borrar_el_almacen() -> None:
    _preparar_datasets("valenciana", "canarias")
    try:
        with TestClient(api_carga.app) as client, TestClient(api_busqueda.app) as busqueda:
            client.delete("/api/load")
            respuesta = client.post("/api/load", json={"fuentes": ["valenciana", "canarias"]})
            assert respuesta.status_code == 200
            informes = respuesta.json()
            assert [i["fuente"] for i in informes] == ["valenciana", "canarias"]
            for i in informes:
                assert i["total"] == i["correctos"] + i["erroneos"] + i["duplicados"]
            total = busqueda.get("/api/search").json()["total"]
            assert total == sum(i["correctos"] for i in informes) > 0

            borrado = client.delete("/api/load")
            assert borrado.status_code == 200
            assert borrado.json()["entidades"] == total
            assert busqueda.get("/api/search").json()["total"] == 0
            assert client.get("/api/load/runs").json() == []
    finally:
        _quitar_datasets("valenciana", "canarias")


def test_fuente_sin_dataset_queda_fallida_con_el_motivo() -> None:
    _quitar_datasets("catalunya")
    with TestClient(api_carga.app) as client, TestClient(api_busqueda.app) as busqueda:
        informe = client.post("/api/load", json={"fuentes": ["catalunya"]}).json()[0]
        client.delete("/api/load")
    assert informe["total"] == 0
    assert any(i["severidad"] == "error" for i in informe["incidencias"])


def test_cargar_sin_fuentes_es_un_error_de_validacion() -> None:
    with TestClient(api_carga.app) as client, TestClient(api_busqueda.app) as busqueda:
        assert client.post("/api/load", json={"fuentes": []}).status_code == 422
        assert client.post("/api/load", json={"fuentes": ["galicia"]}).status_code == 422


def test_busqueda_sin_tildes_ni_mayusculas() -> None:
    _preparar_datasets("valenciana")
    try:
        with TestClient(api_carga.app) as client, TestClient(api_busqueda.app) as busqueda:
            client.delete("/api/load")
            client.post("/api/load", json={"fuentes": ["valenciana"]})
            # En la fuente pone "CENTRO CIVICO-SOCIAL": antes "Cívico" (con tilde) no lo encontraba.
            con_tilde = busqueda.get("/api/search", params={"q": "Cívico"}).json()["total"]
            sin_tilde = busqueda.get("/api/search", params={"q": "civico"}).json()["total"]
            client.delete("/api/load")
    finally:
        _quitar_datasets("valenciana")
    assert con_tilde == sin_tilde > 0
