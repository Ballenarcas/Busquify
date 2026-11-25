from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ...infraestructura.http import ConversorHTTP
from ...infraestructura.persistencia.almacen import AlmacenSQL
from ...infraestructura.persistencia.db import get_session
from ...infraestructura.persistencia.modelos import Entidad

router = APIRouter(prefix="/geocode", tags=["Geocodificación"])


def _lookup(query: str) -> dict[str, float] | None:
    """Conversor de coordenadas (servicio HTTP, Selenium sobre gps-coordinates.net con caché)."""
    try:
        punto = ConversorHTTP().buscar(" ".join(query.split()))
    except Exception:  # noqa: BLE001 - conversor caído: sin coordenadas
        return None
    return {"longitud": punto[1], "latitud": punto[0]} if punto else None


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


@router.get("", summary="Localiza una dirección (Selenium sobre gps-coordinates.net, con caché)")
def geocode_address(query: str = Query(min_length=3, max_length=500)) -> dict[str, float] | None:
    return _lookup(query)


@router.post("/entities/{entity_id}", summary="Obtiene y guarda las coordenadas de una entidad")
def geocode_entity(entity_id: int, session: Session = Depends(get_session)) -> dict[str, float]:
    almacen = AlmacenSQL(session)
    entity = almacen.entidad(entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail="Entidad no encontrada")
    coordinates = _entity_coordinates(entity)
    if coordinates is None:
        raise HTTPException(status_code=404, detail="No se encontró una ubicación para esta entidad")
    almacen.confirmar()
    return coordinates
