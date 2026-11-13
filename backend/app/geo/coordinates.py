"""Cliente del conversor de coordenadas (servicio HTTP, ver app/conversor)."""

from functools import lru_cache

import httpx

from ..config import get_settings


@lru_cache
def cliente_conversor() -> httpx.Client:
    # Un único cliente reutilizado: crear uno por fila multiplica el tiempo de carga.
    return httpx.Client(base_url=get_settings().conversor_url, timeout=120.0)


def utm_to_wgs84(x: float, y: float, zone: int) -> tuple[float, float] | None:
    """(latitud, longitud); ``None`` si el punto no es convertible. Lanza si el servicio falla."""

    respuesta = cliente_conversor().get("/utm", params={"x": x, "y": y, "huso": zone})
    if respuesta.status_code == 422:
        return None
    respuesta.raise_for_status()
    payload = respuesta.json()
    return float(payload["latitud"]), float(payload["longitud"])


def geocodificar(direccion: str) -> tuple[float, float] | None:
    """(latitud, longitud) de una dirección; ``None`` si no se encuentra."""

    respuesta = cliente_conversor().get("/geocodificar", params={"direccion": direccion})
    if respuesta.status_code == 404:
        return None
    respuesta.raise_for_status()
    payload = respuesta.json()
    return float(payload["latitud"]), float(payload["longitud"])
