from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class EntidadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fuente: str
    source_id: str
    nombre: str
    cod_entidad: int
    ambito: str
    direccion: str | None = None
    codigo_postal: str | None = None
    contacto: str | None = None
    url: str | None = None
    localidad_codigo: int | None = None
    localidad_nombre: str | None = None
    provincia_codigo: int | None = None
    provincia_nombre: str | None = None
    descripcion: str | None = None
    latitud: float | None = None
    longitud: float | None = None


class PaginatedEntidades(BaseModel):
    total: int
    page: int
    size: int
    items: list[EntidadOut]


class IncidenciaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    source_id: str | None = None
    campo: str | None = None
    mensaje: str
    severidad: Literal["reparado", "aviso", "error"]


class CargaOut(BaseModel):
    ejecucion_id: int | None = None
    fuente: str
    fichero: str
    total: int
    correctos: int
    reparados: int
    erroneos: int
    duplicados: int = 0
    incidencias: list[IncidenciaOut]


class CargaResumen(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fuente: str
    fichero: str
    estado: str
    iniciada_en: datetime
    finalizada_en: datetime | None = None
    total: int
    correctos: int
    reparados: int
    erroneos: int
    duplicados: int = 0
