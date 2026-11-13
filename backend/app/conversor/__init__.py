"""Conversor de coordenadas: servicio HTTP independiente del ETL.

- ``GET /utm``: UTM (ETRS89) -> WGS84 con pyproj.
- ``GET /geocodificar``: dirección -> lat/lon con Selenium sobre coordenadas-gps.com,
  con caché en fichero (también de los "no encontrado") y pausa entre búsquedas.
"""

import json
import math
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query

from ..config import get_settings
from .geocodificador import GeocodificadorWeb

app = FastAPI(
    title="Conversor de coordenadas",
    description="UTM -> WGS84 y geocodificación de direcciones para el ETL de Busquify.",
)


@lru_cache
def _transformer(epsg: int):
    from pyproj import Transformer

    return Transformer.from_crs(epsg, 4326, always_xy=True)


@app.get("/utm", summary="Convierte UTM ETRS89 (EPSG:258xx) a WGS84")
def utm(x: float, y: float, huso: int = Query(30, ge=1, le=60)) -> dict[str, float]:
    longitud, latitud = _transformer(25800 + huso).transform(x, y)
    if not (math.isfinite(latitud) and math.isfinite(longitud)):
        raise HTTPException(422, f"Punto UTM no convertible: ({x}, {y}) huso {huso}")
    return {"latitud": latitud, "longitud": longitud}


class CacheGeocodificacion:
    """Caché en JSON: dirección -> [lat, lon], o null si la web no la encontró."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        try:
            self._datos: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self._datos = {}

    def __contains__(self, direccion: str) -> bool:
        return direccion in self._datos

    def get(self, direccion: str) -> list[float] | None:
        return self._datos.get(direccion)

    def guardar(self, direccion: str, valor: tuple[float, float] | None) -> None:
        with self._lock:
            self._datos[direccion] = list(valor) if valor else None
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self._datos, ensure_ascii=False, indent=1), encoding="utf-8"
            )


@lru_cache
def obtener_cache() -> CacheGeocodificacion:
    return CacheGeocodificacion(get_settings().geocoder_cache)


@lru_cache
def obtener_geocodificador() -> GeocodificadorWeb:
    settings = get_settings()
    return GeocodificadorWeb(
        settings.geocoder_url, settings.geocoder_navegador, settings.geocoder_pausa
    )


@app.get("/geocodificar", summary="Dirección -> WGS84 (coordenadas-gps.com, con caché)")
def geocodificar(direccion: str = Query(..., min_length=3)) -> dict[str, Any]:
    clave = " ".join(direccion.split()).lower()
    cache = obtener_cache()
    if clave in cache:
        valor, origen = cache.get(clave), "cache"
    else:
        try:
            valor = obtener_geocodificador().buscar(direccion)
        except Exception as exc:  # navegador caído, sin red...: no se cachea
            raise HTTPException(503, f"Geocodificador no disponible: {exc}") from exc
        cache.guardar(clave, valor)
        origen = "web"
    if not valor:
        raise HTTPException(404, f"Dirección no encontrada: {direccion}")
    return {"latitud": valor[0], "longitud": valor[1], "origen": origen}
