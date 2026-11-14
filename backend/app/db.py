from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

settings = get_settings()
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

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
