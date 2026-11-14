"""Carga en el almacén. Los códigos de entidad, localidad y provincia los genera la base de datos."""

from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Entidad, Localidad, Provincia


def obtener_provincia(session: Session, nombre: str) -> Provincia:
    """Devuelve la provincia con ese nombre o la crea (código autogenerado)."""
    provincia = session.scalar(select(Provincia).where(Provincia.nombre == nombre))
    if provincia is None:
        provincia = Provincia(nombre=nombre)
        session.add(provincia)
        session.flush()  # asigna el código autogenerado
    return provincia


def obtener_localidad(session: Session, nombre: str, provincia: Provincia) -> Localidad:
    """Devuelve la localidad (nombre, provincia) o la crea (código autogenerado)."""
    localidad = session.scalar(
        select(Localidad).where(Localidad.nombre == nombre, Localidad.provincia_codigo == provincia.codigo)
    )
    if localidad is None:
        localidad = Localidad(nombre=nombre, provincia=provincia)
        session.add(localidad)
        session.flush()
    return localidad


def upsert_entidad(session: Session, data: dict[str, Any]) -> Literal["insertado", "actualizado"]:
    """Inserta o actualiza la entidad identificada por (fuente, source_id).

    Al actualizar se conserva su cod_entidad: el código no cambia aunque se recargue el fichero.
    """
    data = dict(data)
    localidad_nombre = data.pop("localidad_nombre", None)
    provincia_nombre = data.pop("provincia_nombre", None)

    # Entidad -> Localidad -> Provincia. Sin provincia no se puede situar la localidad.
    localidad = None
    if localidad_nombre and provincia_nombre:
        localidad = obtener_localidad(session, localidad_nombre, obtener_provincia(session, provincia_nombre))

    entidad = session.scalar(
        select(Entidad).where(Entidad.fuente == data["fuente"], Entidad.source_id == data["source_id"])
    )
    resultado: Literal["insertado", "actualizado"] = "actualizado"
    if entidad is None:
        entidad = Entidad()
        session.add(entidad)
        resultado = "insertado"
    for clave, valor in data.items():
        setattr(entidad, clave, valor)
    entidad.localidad = localidad
    session.flush()
    return resultado
