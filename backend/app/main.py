from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .infraestructura.persistencia import modelos  # noqa: F401 - registra las tablas
from .infraestructura.persistencia.db import Base, engine, migrate_schema
from .interfaces.api import geocode, health, load, search

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    migrate_schema()
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description="Integrador de entidades del Tercer Sector (Canarias, Catalunya y Comunitat Valenciana).",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix=settings.api_prefix)
app.include_router(search.router, prefix=settings.api_prefix)
app.include_router(geocode.router, prefix=settings.api_prefix)
app.include_router(load.router, prefix=settings.api_prefix)

app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
