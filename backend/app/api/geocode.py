import threading
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Entidad

router = APIRouter(prefix="/geocode", tags=["Geocodificación"])

_cache: dict[str, dict[str, float] | None] = {}
_request_lock = threading.Lock()
_last_request_at = 0.0
_minimum_interval = 1.1


def _lookup(query: str) -> dict[str, float] | None:
    global _last_request_at
    key = " ".join(query.casefold().split())
    if key in _cache:
        return _cache[key]

    with _request_lock:
        if key in _cache:
            return _cache[key]
        wait = _minimum_interval - (time.monotonic() - _last_request_at)
        if wait > 0:
            time.sleep(wait)
        _last_request_at = time.monotonic()
        try:
            response = httpx.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": query, "format": "jsonv2", "limit": 1, "countrycodes": "es"},
                headers={
                    "User-Agent": "Busquify/0.1 (entity search application)",
                    "Accept-Language": "es",
                },
                timeout=8.0,
            )
            response.raise_for_status()
            places = response.json()
            result = None
            if places:
                longitude, latitude = float(places[0]["lon"]), float(places[0]["lat"])
                if -180 <= longitude <= 180 and -90 <= latitude <= 90:
                    result = {"longitud": longitude, "latitud": latitude}
            _cache[key] = result
            return result
        except (httpx.HTTPError, ValueError, KeyError):
            return None


def _entity_coordinates(entity: Entidad) -> dict[str, float] | None:
    if entity.latitud is not None and entity.longitud is not None:
        return {"longitud": entity.longitud, "latitud": entity.latitud}

    parts = [entity.direccion, entity.codigo_postal, entity.localidad_nombre,
             entity.provincia_nombre, "España"]
    query = ", ".join(str(part).strip() for part in parts if part and str(part).strip())
    if not query:
        return None

    coordinates = _lookup(query)
    if coordinates is None and entity.localidad_nombre:
        fallback = ", ".join(
            str(part).strip()
            for part in (entity.localidad_nombre, entity.provincia_nombre, "España")
            if part
        )
        coordinates = _lookup(fallback)
    if coordinates:
        entity.longitud = coordinates["longitud"]
        entity.latitud = coordinates["latitud"]
    return coordinates


@router.get("", summary="Localiza una dirección con OpenStreetMap")
def geocode_address(query: str = Query(min_length=3, max_length=500)) -> dict[str, float] | None:
    return _lookup(query)


@router.post("/entities/{entity_id}", summary="Obtiene y guarda las coordenadas de una entidad")
def geocode_entity(entity_id: int, session: Session = Depends(get_session)) -> dict[str, float]:
    entity = session.get(Entidad, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="Entidad no encontrada")
    coordinates = _entity_coordinates(entity)
    if coordinates is None:
        raise HTTPException(status_code=404, detail="No se encontró una ubicación para esta entidad")
    session.commit()
    return coordinates
