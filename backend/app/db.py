from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings

settings = get_settings()
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(settings.database_url, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def migrate_schema() -> None:
    """Upgrade an older SQLite store to the global schema while preserving its data."""
    if engine.dialect.name != "sqlite":
        return
    from .models import Entidad

    inspector = inspect(engine)
    column_info = inspector.get_columns("entidades")
    existing = {column["name"] for column in column_info}

    # Older stores had extra NOT NULL columns (pais, estado, etc.). SQLite cannot
    # drop those constraints in place, so rebuild the table while retaining rows.
    legacy_required = any(
        column["name"] in {"pais", "estado"} and not column["nullable"]
        for column in column_info
    )
    if legacy_required:
        indexes = [item["name"] for item in inspector.get_indexes("entidades") if item.get("name")]
        with engine.begin() as connection:
            for index_name in indexes:
                connection.execute(text(f'DROP INDEX IF EXISTS "{index_name}"'))
            connection.execute(text("ALTER TABLE entidades RENAME TO entidades_legacy"))
            Entidad.__table__.create(bind=connection, checkfirst=False)

            legacy_columns = {column["name"] for column in inspect(connection).get_columns("entidades_legacy")}
            legacy_rows = connection.execute(text("SELECT * FROM entidades_legacy")).mappings().all()
            values = []
            for row in legacy_rows:
                def get(name: str):
                    return row[name] if name in legacy_columns else None

                address = " ".join(str(part).strip() for part in (get("calle"), get("numero")) if part)
                contact = " / ".join(str(part).strip() for part in (get("telefono"), get("email")) if part)
                values.append({
                    "id": get("id"), "fuente": get("fuente"), "source_id": get("source_id"),
                    "cod_entidad": get("source_id"), "nombre": get("nombre"),
                    "ambito": "INCLUSION_SOCIAL", "direccion": address or None,
                    "codigo_postal": get("cp"), "contacto": contact or None, "url": get("web"),
                    "localidad_codigo": None, "localidad_nombre": get("municipio"),
                    "provincia_codigo": None, "provincia_nombre": get("provincia"),
                    "descripcion": get("descripcion"), "latitud": get("latitud"),
                    "longitud": get("longitud"), "datos_origen": get("datos_origen"),
                    "creado_en": get("creado_en"), "actualizado_en": get("actualizado_en"),
                })
            if values:
                connection.execute(Entidad.__table__.insert(), values)
            connection.execute(text("DROP TABLE entidades_legacy"))
        inspector = inspect(engine)
        existing = {column["name"] for column in inspector.get_columns("entidades")}

    additions = {
        "cod_entidad": "VARCHAR(200)",
        "ambito": "VARCHAR(80) NOT NULL DEFAULT 'INCLUSION_SOCIAL'",
        "direccion": "VARCHAR(500)",
        "codigo_postal": "VARCHAR(10)",
        "contacto": "VARCHAR(500)",
        "url": "VARCHAR(500)",
        "localidad_codigo": "VARCHAR(20) REFERENCES localidades(codigo)",
        "localidad_nombre": "VARCHAR(200)",
        "provincia_codigo": "VARCHAR(20) REFERENCES provincias(codigo)",
        "provincia_nombre": "VARCHAR(150)",
    }
    with engine.begin() as connection:
        for name, definition in additions.items():
            if name not in existing:
                connection.execute(text(f"ALTER TABLE entidades ADD COLUMN {name} {definition}"))
        for name in ("cod_entidad", "ambito", "codigo_postal", "localidad_codigo", "localidad_nombre", "provincia_codigo", "provincia_nombre"):
            connection.execute(text(f"CREATE INDEX IF NOT EXISTS ix_entidades_{name} ON entidades ({name})"))


class Base(DeclarativeBase):
    pass


def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
