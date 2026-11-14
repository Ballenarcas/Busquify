from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from ..db import get_session
from ..models import Entidad, Localidad, Provincia
from ..schemas import PaginatedEntidades

router = APIRouter(prefix="/search", tags=["Búsqueda"])


def _apply_filters(
    stmt: Select,
    *,
    q: str | None,
    ambito: str | None,
    localidad: str | None,
    provincia: str | None,
    codigo_postal: str | None,
    direccion: str | None,
    fuente: str | None,
    bbox: list[float] | None,
) -> Select:
    if q:
        stmt = stmt.where(Entidad.nombre.ilike(f"%{q}%"))
    if localidad:
        stmt = stmt.where(Entidad.localidad.has(Localidad.nombre.ilike(f"%{localidad}%")))
    if provincia:
        stmt = stmt.where(Entidad.localidad.has(Localidad.provincia.has(Provincia.nombre.ilike(f"%{provincia}%"))))
    if ambito:
        stmt = stmt.where(Entidad.ambito.ilike(f"%{ambito}%"))
    if codigo_postal:
        stmt = stmt.where(Entidad.codigo_postal == codigo_postal)
    if direccion:
        stmt = stmt.where(Entidad.direccion.ilike(f"%{direccion}%"))
    if fuente:
        stmt = stmt.where(Entidad.fuente == fuente.lower())
    if bbox:
        min_lon, min_lat, max_lon, max_lat = bbox
        stmt = stmt.where(
            Entidad.longitud.between(min_lon, max_lon),
            Entidad.latitud.between(min_lat, max_lat),
        )
    return stmt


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
    stmt = _apply_filters(select(Entidad), **filters)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = session.scalars(
        stmt.order_by(Entidad.nombre).offset((page - 1) * size).limit(size)
    ).all()
    return PaginatedEntidades(total=total, page=page, size=size, items=items)


@router.get("/geojson", summary="Resultados en formato GeoJSON para el mapa")
def search_geojson(
    q: str | None = None,
    localidad: str | None = None,
    provincia: str | None = None,
    ambito: str | None = None,
    codigo_postal: str | None = None,
    direccion: str | None = None,
    fuente: str | None = None,
    bbox: str | None = None,
    limit: int = Query(1000, ge=1, le=5000),
    session: Session = Depends(get_session),
) -> dict:
    filters = _filters(q, localidad, provincia, ambito, codigo_postal, direccion, fuente, bbox)
    stmt = _apply_filters(select(Entidad), **filters)
    entities = session.scalars(stmt.order_by(Entidad.nombre).limit(limit)).all()
    features = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [entity.longitud, entity.latitud]},
            "properties": {
                "id": entity.id,
                "nombre": entity.nombre,
                "ambito": entity.ambito,
                "localidad": entity.localidad_nombre,
                "provincia": entity.provincia_nombre,
                "fuente": entity.fuente,
            },
        }
        for entity in entities
        if entity.longitud is not None and entity.latitud is not None
    ]
    return {"type": "FeatureCollection", "features": features}
