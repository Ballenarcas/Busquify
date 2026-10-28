from functools import lru_cache

import httpx

from ..config import get_settings


def _utm_epsg(zone: int) -> int:
    if not 1 <= zone <= 60:
        raise ValueError(f"Huso UTM inválido: {zone}")
    return 25800 + zone


@lru_cache
def _get_transformer(epsg: int):
    from pyproj import Transformer

    return Transformer.from_crs(epsg, 4326, always_xy=True)


def utm_to_wgs84(x: float, y: float, zone: int) -> tuple[float, float]:
    settings = get_settings()
    if settings.coordinates_service_url:
        response = httpx.get(
            settings.coordinates_service_url,
            params={"x": x, "y": y, "zone": zone},
            timeout=10.0,
        )
        response.raise_for_status()
        payload = response.json()
        return float(payload["latitud"]), float(payload["longitud"])

    try:
        transformer = _get_transformer(_utm_epsg(zone))
    except ImportError as exc:
        raise RuntimeError(
            "pyproj no está instalado y no hay servicio de coordenadas configurado"
        ) from exc

    longitud, latitud = transformer.transform(x, y)
    return latitud, longitud
