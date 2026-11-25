"""Arquitectura: la regla de dependencias de clean architecture y los servicios del diagrama."""

import ast
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.servicios import conversor
from app.servicios.wrappers import canarias, catalunya, valenciana
from conftest import FIXTURES

APP = Path(__file__).resolve().parents[1] / "app"

# Lo que cada capa NO puede importar: las dependencias solo apuntan hacia dentro.
PROHIBIDO = {
    "dominio": ("aplicacion", "infraestructura", "interfaces", "servicios", "composicion", "config",
                "fastapi", "sqlalchemy", "httpx", "selenium"),
    "aplicacion": ("infraestructura", "interfaces", "servicios", "composicion",
                   "fastapi", "sqlalchemy", "httpx", "selenium"),
}


def _importados(fichero: Path) -> set[str]:
    nombres = set()
    for nodo in ast.walk(ast.parse(fichero.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            nombres |= {a.name for a in nodo.names}
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            nombres.add(nodo.module)
    return nombres


@pytest.mark.parametrize("capa", PROHIBIDO)
def test_regla_de_dependencias(capa) -> None:
    infracciones = [
        f"{f.relative_to(APP)} importa {m}"
        for f in (APP / capa).rglob("*.py")
        for m in _importados(f)
        if any(p in m.split(".") for p in PROHIBIDO[capa])
    ]
    assert infracciones == []


@pytest.mark.parametrize("modulo, fichero, campo", [
    (canarias, "canarias.json", "numero_registro"),
    (catalunya, "catalunya.xml", "n_mero_registre"),
    (valenciana, "valenciana.csv", "ni_centro"),
])
def test_cada_wrapper_sirve_su_fuente_como_json_paginado(modulo, fichero, campo) -> None:
    respuesta = TestClient(modulo.app).get(
        "/registros", params={"fichero": str(FIXTURES / fichero), "offset": 1, "limit": 2}
    )
    assert respuesta.status_code == 200
    pagina = respuesta.json()
    assert pagina["offset"] == 1 and len(pagina["registros"]) == 2 and pagina["total"] > 2
    assert campo in pagina["registros"][0]


def test_wrappers_sin_coordenadas_piden_al_conversor_y_cv_no() -> None:
    def primero(modulo, fichero):
        return TestClient(modulo.app).get("/registros", params={"fichero": str(FIXTURES / fichero)}).json()["registros"][0]

    assert "_coordenadas" in primero(canarias, "canarias.json")      # sin caché: None, pero se ha preguntado
    assert "_coordenadas" in primero(catalunya, "catalunya.xml")
    assert "_coordenadas" not in primero(valenciana, "valenciana.csv")  # CV trae sus coordenadas (UTM)


def test_wrapper_rechaza_ficheros_fuera_de_las_carpetas_permitidas() -> None:
    respuesta = TestClient(canarias.app).get("/registros", params={"fichero": "C:/Windows/win.ini"})
    assert respuesta.status_code in (403, 404)


def test_wrappers_y_conversor_publican_openapi() -> None:
    for modulo, ruta in ((canarias, "/registros"), (catalunya, "/registros"), (valenciana, "/registros"),
                         (conversor, "/coordenadas")):
        assert ruta in TestClient(modulo.app).get("/openapi.json").json()["paths"]


def test_conversor_utm_a_wgs84() -> None:
    cliente = TestClient(conversor.app)
    punto = cliente.get("/utm", params={"x": 724558, "y": 4371330, "huso": 30}).json()
    assert 39.4 < punto["latitud"] < 39.5 and -0.4 < punto["longitud"] < -0.3


def test_conversor_usa_su_cache_sin_abrir_el_navegador(tmp_path, monkeypatch) -> None:
    from app.servicios.conversor import geocodificador as g

    cache = tmp_path / "geo.json"
    cache.write_text(json.dumps({"reverse|39.000000,-0.500000": {"lat": 39.0, "lon": -0.5, "direccion": "Calle Colón, 46001 València, Spain", "address": {"postcode": "46001", "city": "València"}}}), encoding="utf-8")
    monkeypatch.setattr(g, "get_geocodificador", lambda: g.Geocodificador(cache, activo=False))
    monkeypatch.setattr(conversor, "get_geocodificador", g.get_geocodificador)
    cliente = TestClient(conversor.app)
    assert cliente.get("/codigo-postal", params={"latitud": 39.0, "longitud": -0.5}).json() == {"codigo_postal": "46001"}
    assert cliente.get("/codigo-postal", params={"latitud": 40.0, "longitud": -3.0}).status_code == 404
