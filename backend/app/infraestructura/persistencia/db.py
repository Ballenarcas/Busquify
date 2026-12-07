from collections.abc import Generator

import sqlite3
import unicodedata

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from ...config import get_settings

settings = get_settings()
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

def sin_tildes(valor: str | None) -> str | None:
    """'València' -> 'valencia': forma de comparar en las búsquedas (sin tildes ni mayúsculas)."""
    if valor is None:
        return None
    t = unicodedata.normalize("NFKD", str(valor))
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


@event.listens_for(Engine, "connect")
def _registrar_funciones(conexion, _registro) -> None:
    # Función SQL sin_tildes() en cada conexión SQLite (las búsquedas la usan con LIKE).
    if isinstance(conexion, sqlite3.Connection):
        conexion.create_function("sin_tildes", 1, sin_tildes, deterministic=True)
        # La API de búsqueda y la de carga son procesos distintos sobre el mismo almacén: con WAL
        # una carga no bloquea las búsquedas, y busy_timeout espera en vez de fallar si coinciden.
        conexion.execute("PRAGMA busy_timeout = 10000")
        if conexion.execute("PRAGMA database_list").fetchone()[2]:  # base en fichero, no en memoria
            conexion.execute("PRAGMA journal_mode = WAL")


engine = create_engine(settings.database_url, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def migrate_schema() -> None:
    """Adapta un almacén SQLite antiguo al esquema actual.

    Si la base es de la versión con códigos de las fuentes (localidades sin provincia, entidades
    con columna 'id'), se rehace vacía: los datos se recargan desde data/raw al arrancar.
    """
    if engine.dialect.name != "sqlite":
        return
    inspector = inspect(engine)
    tablas = set(inspector.get_table_names())
    columnas = {t: {c["name"] for c in inspector.get_columns(t)} for t in ("entidades", "localidades", "cargas") if t in tablas}

    antigua = ("localidades" in columnas and "provincia_codigo" not in columnas["localidades"]) or (
        "entidades" in columnas and "id" in columnas["entidades"]
    )
    if antigua:
        with engine.begin() as connection:
            for tabla in ("entidades", "entidades_legacy", "localidades", "provincias", "cargas"):
                connection.execute(text(f'DROP TABLE IF EXISTS "{tabla}"'))
        Base.metadata.create_all(bind=engine)
        return

    if "cargas" in columnas and "duplicados" not in columnas["cargas"]:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE cargas ADD COLUMN duplicados INTEGER DEFAULT 0"))


class Base(DeclarativeBase):
    pass


def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
