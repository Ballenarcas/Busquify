from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..db import get_session
from ..geo.geocoder import get_geocodificador
from ..models import Entidad

router = APIRouter(prefix="/geocode", tags=["Geocodificación"])


def _lookup(query: str) -> dict[str, float] | None:
    """Coordenadas de un texto con el scraper Selenium de gps-coordinates.net (con caché)."""
    geocodificador = get_geocodificador()
    punto = geocodificador.buscar_texto(query)
    geocodificador.guardar()
    if punto is None:
        return None
    latitude, longitude = punto
    if -180 <= longitude <= 180 and -90 <= latitude <= 90:
        return {"longitud": longitude, "latitud": latitude}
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


@router.get("", summary="Localiza una dirección con el scraper de gps-coordinates.net")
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
