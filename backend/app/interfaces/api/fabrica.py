"""Montaje común de las dos APIs del back-end (búsqueda y carga): almacén, CORS y /health.

Las dos comparten el almacén de datos, pero son servicios distintos, cada uno en su puerto.
"""

import time
from collections.abc import Iterable
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import OperationalError

from ...config import get_settings
from ...infraestructura.persistencia import modelos  # noqa: F401 - registra las tablas
from ...infraestructura.persistencia.db import Base, engine, migrate_schema
from . import health


def preparar_almacen(intentos: int = 5) -> None:
    """Crea las tablas que falten. Las dos APIs arrancan a la vez sobre el mismo almacén: si la otra
    está creando la misma tabla en ese momento, falla con "already exists" y se vuelve a intentar."""
    for intento in range(intentos):
        try:
            Base.metadata.create_all(bind=engine)
            migrate_schema()
            return
        except OperationalError:
            if intento == intentos - 1:
                raise
            time.sleep(0.5)


def crear_api(titulo: str, descripcion: str, routers: Iterable[APIRouter]) -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.ensure_directories()
        preparar_almacen()
        yield

    app = FastAPI(title=titulo, version=settings.version, description=descripcion, lifespan=lifespan)
    # La web se sirve desde otro origen (otro puerto): sin CORS el navegador bloquearía las llamadas.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router, prefix=settings.api_prefix)
    for router in routers:
        app.include_router(router, prefix=settings.api_prefix)
    return app
