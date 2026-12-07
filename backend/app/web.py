"""Front-end: sirve la web estática (formularios de búsqueda y de carga, y el mapa).

No tiene lógica: el navegador llama directamente a la API de búsqueda y a la de carga.

    uvicorn app.web:app --port 8000               (python -m app.lanzador la arranca con las demás)
"""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import get_settings

app = FastAPI(title="Busquify · web", docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/", StaticFiles(directory=get_settings().frontend_dir, html=True), name="frontend")
