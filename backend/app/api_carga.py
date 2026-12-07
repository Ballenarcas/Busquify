"""API de carga: la usa el formulario de carga. Pide los registros a los wrappers (HTTP), los
transforma con los extractores (que usan el conversor de coordenadas) y llena o vacía el almacén.

    uvicorn app.api_carga:app --port 8002         (python -m app.lanzador la arranca con las demás)
"""

from .interfaces.api import load
from .interfaces.api.fabrica import crear_api

app = crear_api(
    "Busquify · API de carga",
    "Carga en el almacén de datos las fuentes seleccionadas (cada una a través de su wrapper), "
    "borra el almacén y consulta el historial de cargas.",
    [load.router],
)
