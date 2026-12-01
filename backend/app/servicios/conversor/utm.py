"""UTM (ETRS89) -> WGS84 con pyproj."""

import math
from functools import lru_cache


@lru_cache
def _transformador(huso: int):
    from pyproj import Transformer

    return Transformer.from_crs(25800 + huso, 4326, always_xy=True)  # EPSG:258xx -> EPSG:4326


def utm_a_wgs84(x: float, y: float, huso: int) -> tuple[float, float] | None:
    """(latitud, longitud), o None si el punto no se puede convertir."""
    if not 1 <= huso <= 60:
        raise ValueError(f"Huso UTM inválido: {huso}")
    longitud, latitud = _transformador(huso).transform(x, y)
    if not (math.isfinite(latitud) and math.isfinite(longitud)):
        return None
    return latitud, longitud
