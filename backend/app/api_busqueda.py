"""API de búsqueda: la usan el formulario de búsqueda y el mashup del mapa. Solo lee el almacén.

    uvicorn app.api_busqueda:app --port 8001      (python -m app.lanzador la arranca con las demás)
"""

from .interfaces.api import search
from .interfaces.api.fabrica import crear_api

app = crear_api(
    "Busquify · API de búsqueda",
    "Busca entidades del Tercer Sector (Canarias, Catalunya y Comunitat Valenciana) en el almacén "
    "de datos, por localidad, código postal, provincia y tipo. `/search/geojson` da los resultados "
    "como GeoJSON para el mapa.",
    [search.router],
)
