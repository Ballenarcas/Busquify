"""Almacén de datos con SQLAlchemy: implementa el puerto Almacen de la aplicación.

Los códigos de entidad, localidad y provincia los genera la base de datos.
"""

import json
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import Select, delete, func, select
from sqlalchemy.orm import Session

from ...dominio.informe import PipelineReport
from .db import sin_tildes
from .modelos import CargaEjecucion, Entidad, Localidad, Provincia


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


def _contiene(columna, valor: str):
    """Coincidencia parcial sin distinguir tildes ni mayúsculas: 'valencia' encuentra 'València'."""
    return func.sin_tildes(columna).like(f"%{sin_tildes(valor.strip())}%")


def _filtrar(stmt: Select, filtros: dict[str, Any]) -> Select:
    if q := filtros.get("q"):
        stmt = stmt.where(_contiene(Entidad.nombre, q))
    if localidad := filtros.get("localidad"):
        stmt = stmt.where(Entidad.localidad.has(_contiene(Localidad.nombre, localidad)))
    if provincia := filtros.get("provincia"):
        stmt = stmt.where(Entidad.localidad.has(Localidad.provincia.has(_contiene(Provincia.nombre, provincia))))
    if ambito := filtros.get("ambito"):
        stmt = stmt.where(Entidad.ambito == ambito.strip().upper())
    if codigo_postal := filtros.get("codigo_postal"):
        stmt = stmt.where(Entidad.codigo_postal == codigo_postal.strip())
    if direccion := filtros.get("direccion"):
        stmt = stmt.where(_contiene(Entidad.direccion, direccion))
    if fuente := filtros.get("fuente"):
        stmt = stmt.where(Entidad.fuente == fuente.lower())
    if bbox := filtros.get("bbox"):
        min_lon, min_lat, max_lon, max_lat = bbox
        stmt = stmt.where(Entidad.longitud.between(min_lon, max_lon), Entidad.latitud.between(min_lat, max_lat))
    return stmt


class AlmacenSQL:
    """Implementación del puerto Almacen sobre una sesión de SQLAlchemy."""

    def __init__(self, session: Session) -> None:
        self.session = session

    # ------------------------------------------------------------ cargas
    def iniciar_carga(self, fuente: str, fichero: str) -> int:
        ejecucion = CargaEjecucion(fuente=fuente, fichero=fichero, estado="en_curso")
        self.session.add(ejecucion)
        self.session.commit()
        return ejecucion.id

    def guardar_entidad(self, entidad: dict[str, Any]) -> str:
        with self.session.begin_nested():  # si falla, solo se pierde esta entidad
            return upsert_entidad(self.session, entidad)

    def deshacer(self) -> None:
        self.session.rollback()

    def terminar_carga(self, ejecucion_id: int, informe: PipelineReport, estado: str) -> None:
        ejecucion = self.session.get(CargaEjecucion, ejecucion_id)
        if ejecucion is None:
            return
        ejecucion.estado = estado
        ejecucion.total = informe.total
        ejecucion.correctos = informe.correctos
        ejecucion.reparados = informe.reparados
        ejecucion.erroneos = informe.erroneos
        ejecucion.duplicados = informe.duplicados
        ejecucion.incidencias = json.dumps([asdict(i) for i in informe.incidencias], ensure_ascii=False)
        ejecucion.finalizada_en = datetime.now(timezone.utc)
        self.session.commit()

    def historial(self, limite: int) -> list[CargaEjecucion]:
        return list(self.session.scalars(select(CargaEjecucion).order_by(CargaEjecucion.id.desc()).limit(limite)))

    def borrar_todo(self) -> dict[str, int]:
        borradas = {}
        for nombre, modelo in (("entidades", Entidad), ("localidades", Localidad),
                               ("provincias", Provincia), ("cargas", CargaEjecucion)):
            borradas[nombre] = self.session.execute(delete(modelo)).rowcount or 0
        self.session.commit()
        return borradas

    # ------------------------------------------------------------ búsqueda
    def buscar(self, filtros: dict[str, Any], pagina: int, tamano: int) -> tuple[int, list[Entidad]]:
        stmt = _filtrar(select(Entidad), filtros)
        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = self.session.scalars(stmt.order_by(Entidad.nombre).offset((pagina - 1) * tamano).limit(tamano))
        return total, list(items)

    def buscar_con_coordenadas(self, filtros: dict[str, Any], limite: int) -> list[Entidad]:
        stmt = _filtrar(select(Entidad), filtros).where(Entidad.latitud.is_not(None), Entidad.longitud.is_not(None))
        return list(self.session.scalars(stmt.order_by(Entidad.nombre).limit(limite)))

    def entidad(self, entidad_id: int) -> Entidad | None:
        return self.session.get(Entidad, entidad_id)

    def confirmar(self) -> None:
        self.session.commit()
