from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .api import geocode, health, load, search, wrappers
from .config import get_settings
from .db import Base, SessionLocal, engine, migrate_schema
from .etl.pipeline import FUENTES_SOPORTADAS, run_pipeline

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    migrate_schema()
    # Bootstrap the included sample datasets on the first launch. ETL keys make this idempotent.
    with SessionLocal() as session:
        from sqlalchemy import func, select
        from .models import Entidad

        if not session.scalar(select(func.count()).select_from(Entidad)):
            defaults = {
                "canarias": "datos-abiertos-csv-segundo-trimestre26.json",
                "catalunya": "Entitats_ONGD_pretty.xml",
                "valenciana": "entidades_CV.csv",
            }
            for fuente in FUENTES_SOPORTADAS:
                dataset = settings.raw_data_dir / fuente / defaults[fuente]
                if dataset.is_file():
                    run_pipeline(session, fuente, dataset)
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
app.include_router(wrappers.router, prefix=settings.api_prefix)

app.mount("/", StaticFiles(directory=settings.frontend_dir, html=True), name="frontend")
