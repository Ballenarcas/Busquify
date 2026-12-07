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


FUENTES = [
    (canarias, "canarias", "canarias.json", "numero_registro"),
    (catalunya, "catalunya", "catalunya.xml", "n_mero_registre"),
    (valenciana, "valenciana", "valenciana.csv", "ni_centro"),
]


@pytest.mark.parametrize("modulo, fuente, fichero, campo", FUENTES)
def test_cada_wrapper_sirve_su_dataset_como_json_paginado(modulo, fuente, fichero, campo, tmp_path, monkeypatch) -> None:
    """GET /registros: el wrapper lee el dataset de SU disco (como si estuviera en otro servidor)."""
    from app.config import get_settings
    from app.servicios.wrappers import DATASETS

    destino = tmp_path / DATASETS[fuente]
    destino.parent.mkdir(parents=True)
    destino.write_bytes((FIXTURES / fichero).read_bytes())
    monkeypatch.setattr(get_settings(), "raw_data_dir", tmp_path)

    respuesta = TestClient(modulo.app).get("/registros", params={"offset": 1, "limit": 2})
    assert respuesta.status_code == 200
    pagina = respuesta.json()
    assert pagina["offset"] == 1 and len(pagina["registros"]) == 2 and pagina["total"] > 2
    assert campo in pagina["registros"][0]


@pytest.mark.parametrize("modulo, fuente, fichero, campo", FUENTES)
def test_cada_wrapper_traduce_un_fichero_enviado(modulo, fuente, fichero, campo) -> None:
    """POST /registros: se le envía el fichero, sin compartir disco con la API de carga."""
    with open(FIXTURES / fichero, "rb") as f:
        respuesta = TestClient(modulo.app).post("/registros", files={"file": (fichero, f)})
    assert respuesta.status_code == 200
    registros = respuesta.json()["registros"]
    assert campo in registros[0]
    # Los wrappers solo cambian el formato: no geocodifican (eso lo hace el extractor).
    assert all("_coordenadas" not in r for r in registros)


def test_wrapper_sin_dataset_responde_404(tmp_path, monkeypatch) -> None:
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "raw_data_dir", tmp_path)
    assert TestClient(canarias.app).get("/registros").status_code == 404


def test_wrapper_con_fichero_mal_formado_responde_422() -> None:
    respuesta = TestClient(catalunya.app).post("/registros", files={"file": ("roto.xml", b"<registre_ongd><entitat>")})
    assert respuesta.status_code == 422


def test_las_cinco_apis_son_servicios_distintos() -> None:
    """Enunciado: búsqueda, carga y un wrapper por fuente, cada uno con su API documentada."""
    from app import api_busqueda, api_carga

    rutas = {m: set(TestClient(m.app).get("/openapi.json").json()["paths"])
             for m in (api_busqueda, api_carga, canarias, catalunya, valenciana)}
    assert "/api/search" in rutas[api_busqueda] and not any(r.startswith("/api/load") for r in rutas[api_busqueda])
    assert "/api/load" in rutas[api_carga] and not any(r.startswith("/api/search") for r in rutas[api_carga])
    for wrapper in (canarias, catalunya, valenciana):
        assert rutas[wrapper] == {"/registros"}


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
