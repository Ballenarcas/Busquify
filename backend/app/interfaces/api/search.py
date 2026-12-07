from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ...aplicacion.cargar import buscar_entidades, entidades_en_mapa
from ...infraestructura.persistencia.almacen import AlmacenSQL
from ...infraestructura.persistencia.db import get_session
from .esquemas import PaginatedEntidades

router = APIRouter(prefix="/search", tags=["Búsqueda"])


def _parse_bbox(bbox: str | None) -> list[float] | None:
    if not bbox:
        return None
    try:
        values = [float(part) for part in bbox.split(",")]
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="bbox debe tener el formato minLon,minLat,maxLon,maxLat"
        ) from exc
    if len(values) != 4:
        raise HTTPException(
            status_code=400, detail="bbox debe tener el formato minLon,minLat,maxLon,maxLat"
        )
    min_lon, min_lat, max_lon, max_lat = values
    if min_lon > max_lon or min_lat > max_lat:
        raise HTTPException(status_code=400, detail="bbox con coordenadas invertidas")
    return values


def _filters(
    q: str | None,
    localidad: str | None,
    provincia: str | None,
    ambito: str | None,
    codigo_postal: str | None,
    direccion: str | None,
    fuente: str | None,
    bbox: str | None,
) -> dict:
    return {
        "q": q,
        "localidad": localidad,
        "provincia": provincia,
        "ambito": ambito,
        "codigo_postal": codigo_postal,
        "direccion": direccion,
        "fuente": fuente,
        "bbox": _parse_bbox(bbox),
    }


@router.get("", response_model=PaginatedEntidades, summary="Busca entidades en el almacén")
def search_entities(
    q: str | None = Query(None, description="Nombre o parte del nombre"),
    localidad: str | None = Query(None, description="Nombre de localidad"),
    provincia: str | None = Query(None, description="Nombre de provincia"),
    ambito: str | None = Query(None, description="Ámbito normalizado"),
    codigo_postal: str | None = Query(None, description="Código postal exacto"),
    direccion: str | None = Query(None, description="Dirección o parte de ella"),
    fuente: str | None = Query(None, description="Fuente: canarias, catalunya o valenciana"),
    bbox: str | None = Query(None, description="minLon,minLat,maxLon,maxLat para el mapa"),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=200),
    session: Session = Depends(get_session),
) -> PaginatedEntidades:
    filters = _filters(q, localidad, provincia, ambito, codigo_postal, direccion, fuente, bbox)
    total, items = buscar_entidades(AlmacenSQL(session), filters, page, size)
    return PaginatedEntidades(total=total, page=page, size=size, items=items)


@router.get("/geojson", summary="Entidades con coordenadas en GeoJSON (lo usa el mashup del mapa)")
def search_geojson(
    q: str | None = None,
    localidad: str | None = None,
    provincia: str | None = None,
    ambito: str | None = None,
    codigo_postal: str | None = None,
    direccion: str | None = None,
    fuente: str | None = None,
    bbox: str | None = None,
    limit: int = Query(1000, ge=1, le=20000),
    session: Session = Depends(get_session),
) -> dict:
    filters = _filters(q, localidad, provincia, ambito, codigo_postal, direccion, fuente, bbox)
    entities = entidades_en_mapa(AlmacenSQL(session), filters, limit)
    features = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [entity.longitud, entity.latitud]},
            "properties": {
                "id": entity.id,
                "nombre": entity.nombre,
                "ambito": entity.ambito,
                "direccion": entity.direccion,
                "codigo_postal": entity.codigo_postal,
                "localidad": entity.localidad_nombre,
                "provincia": entity.provincia_nombre,
                "contacto": entity.contacto,
                "url": entity.url,
                "fuente": entity.fuente,
            },
        }
        for entity in entities
    ]
    return {"type": "FeatureCollection", "features": features}
