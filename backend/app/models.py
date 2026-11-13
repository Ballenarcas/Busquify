from datetime import datetime

from sqlalchemy import (
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .etl.mappings import AMBITOS


class Provincia(Base):
    __tablename__ = "provincias"
    codigo: Mapped[str] = mapped_column(String(2), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), index=True)


class Localidad(Base):
    __tablename__ = "localidades"
    codigo: Mapped[str] = mapped_column(String(80), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(200), index=True)
    # Relación en_provincia (1..* -> 1).
    provincia_codigo: Mapped[str] = mapped_column(ForeignKey("provincias.codigo"), index=True)

    provincia: Mapped[Provincia] = relationship()


class Entidad(Base):
    __tablename__ = "entidades"
    __table_args__ = (
        UniqueConstraint("fuente", "source_id", name="uq_entidades_fuente_source_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    fuente: Mapped[str] = mapped_column(String(20), index=True)
    source_id: Mapped[str] = mapped_column(String(200), index=True)

    cod_entidad: Mapped[str | None] = mapped_column(String(200), index=True)
    nombre: Mapped[str] = mapped_column(String(300), index=True)
    # native_enum=False + create_constraint: CHECK con los 12 valores también en SQLite.
    ambito: Mapped[str] = mapped_column(
        Enum(*AMBITOS, name="ambito", native_enum=False, create_constraint=True, length=60),
        index=True,
    )
    direccion: Mapped[str | None] = mapped_column(String(500))
    codigo_postal: Mapped[str | None] = mapped_column(String(10), index=True)
    longitud: Mapped[float | None] = mapped_column(Float, index=True)
    latitud: Mapped[float | None] = mapped_column(Float, index=True)
    descripcion: Mapped[str | None] = mapped_column(Text)
    contacto: Mapped[str | None] = mapped_column(String(500))
    url: Mapped[str | None] = mapped_column(String(500))
    # Relación en_localidad (* -> 1); la provincia se obtiene a través de la localidad.
    localidad_codigo: Mapped[str | None] = mapped_column(ForeignKey("localidades.codigo"), index=True)

    datos_origen: Mapped[str | None] = mapped_column(Text)
    creado_en: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    localidad: Mapped[Localidad | None] = relationship()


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
    incidencias: Mapped[str | None] = mapped_column(Text)
