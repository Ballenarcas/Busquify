"""Almacén de datos según el esquema global: Entidad -> Localidad -> Provincia.

Los tres códigos (cod_entidad, Localidad.codigo, Provincia.codigo) los AUTOGENERA el almacén
(enteros autoincrementales). Los identificadores de las fuentes no se usan como códigos:
  - La entidad se reconoce entre recargas por (fuente, source_id).
  - La localidad se reconoce por (nombre, provincia) y la provincia por su nombre.
"""

from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship, synonym

from .db import Base
from ...dominio.normalizacion import AMBITOS


class Provincia(Base):
    __tablename__ = "provincias"

    codigo: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(150), unique=True, index=True)

    localidades: Mapped[list["Localidad"]] = relationship(back_populates="provincia")


class Localidad(Base):
    __tablename__ = "localidades"
    __table_args__ = (
        UniqueConstraint("nombre", "provincia_codigo", name="uq_localidades_nombre_provincia"),
    )

    codigo: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(200), index=True)
    # en_provincia (1..* -> 1)
    provincia_codigo: Mapped[int] = mapped_column(ForeignKey("provincias.codigo"), index=True)

    provincia: Mapped[Provincia] = relationship(back_populates="localidades", lazy="joined")
    entidades: Mapped[list["Entidad"]] = relationship(back_populates="localidad")


class Entidad(Base):
    __tablename__ = "entidades"
    __table_args__ = (
        UniqueConstraint("fuente", "source_id", name="uq_entidades_fuente_source_id"),
    )

    cod_entidad: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id = synonym("cod_entidad")  # La API y el frontend siguen usando 'id'.

    # Trazabilidad: de qué fuente y qué registro viene (clave para las recargas).
    fuente: Mapped[str] = mapped_column(String(20), index=True)
    source_id: Mapped[str] = mapped_column(String(200), index=True)

    nombre: Mapped[str] = mapped_column(String(300), index=True)
    # Enum + CHECK: la base de datos solo admite los 12 ámbitos del enunciado (también en SQLite).
    ambito: Mapped[str] = mapped_column(
        Enum(*AMBITOS, name="ambito", native_enum=False, create_constraint=True, length=80), index=True
    )
    direccion: Mapped[str | None] = mapped_column(String(500))
    codigo_postal: Mapped[str | None] = mapped_column(String(10), index=True)
    longitud: Mapped[float | None] = mapped_column(Float, index=True)
    latitud: Mapped[float | None] = mapped_column(Float, index=True)
    descripcion: Mapped[str | None] = mapped_column(Text)
    contacto: Mapped[str | None] = mapped_column(String(500))
    url: Mapped[str | None] = mapped_column(String(500))

    # en_localidad (* -> 1)
    localidad_codigo: Mapped[int | None] = mapped_column(ForeignKey("localidades.codigo"), index=True)
    localidad: Mapped[Localidad | None] = relationship(back_populates="entidades", lazy="joined")

    datos_origen: Mapped[str | None] = mapped_column(Text)
    
    # creado_en: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # actualizado_en: Mapped[datetime] = mapped_column(
    #    DateTime, server_default=func.now(), onupdate=func.now()
    #)
    

    # Atajos de lectura para la API (se navega Entidad -> Localidad -> Provincia).
    @property
    def localidad_nombre(self) -> str | None:
        return self.localidad.nombre if self.localidad else None

    @property
    def provincia_codigo(self) -> int | None:
        return self.localidad.provincia_codigo if self.localidad else None

    @property
    def provincia_nombre(self) -> str | None:
        return self.localidad.provincia.nombre if self.localidad else None


class CargaEjecucion(Base):
    __tablename__ = "cargas"

    id: Mapped[int] = mapped_column(primary_key=True)
    fuente: Mapped[str] = mapped_column(String(20), index=True)
    fichero: Mapped[str] = mapped_column(String(500))
    estado: Mapped[str] = mapped_column(String(30), default="en_curso")
    iniciada_en: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    finalizada_en: Mapped[datetime | None] = mapped_column(DateTime)
    total: Mapped[int] = mapped_column(Integer, default=0)
    correctos: Mapped[int] = mapped_column(Integer, default=0)
    reparados: Mapped[int] = mapped_column(Integer, default=0)
    erroneos: Mapped[int] = mapped_column(Integer, default=0)
    duplicados: Mapped[int] = mapped_column(Integer, default=0)
    incidencias: Mapped[str | None] = mapped_column(Text)
