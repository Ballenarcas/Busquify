"""Conversor de coordenadas: servicio HTTP independiente (diagrama de arquitectura del enunciado).

- GET /utm             UTM ETRS89 -> WGS84 (pyproj). Lo usa el extractor de la C. Valenciana.
- GET /coordenadas     dirección -> coordenadas y CP (Selenium sobre el visor de CartoCiudad, con la
                       validación de geocodificador.py). Lo usan los extractores de Canarias y Catalunya.
- GET /codigo-postal   coordenadas -> CP (búsqueda inversa en gps-coordinates.net). Lo usa el extractor de la C. Valenciana.
- GET /buscar          texto libre -> coordenadas (consultas manuales desde /docs).

Todas las respuestas pasan por la caché data/cache/geocode_web.json.
"""

from fastapi import FastAPI, HTTPException, Query

from .geocodificador import get_geocodificador
from .utm import utm_a_wgs84

app = FastAPI(
    title="Conversor de coordenadas",
    description="UTM -> WGS84, dirección -> coordenadas y coordenadas -> código postal.",
)


@app.get("/utm", summary="UTM ETRS89 (EPSG:258xx) -> WGS84")
def utm(x: float, y: float, huso: int = Query(30, ge=1, le=60)) -> dict[str, float]:
    punto = utm_a_wgs84(x, y, huso)
    if punto is None:
        raise HTTPException(422, f"Punto UTM no convertible: ({x}, {y}) huso {huso}")
    return {"latitud": punto[0], "longitud": punto[1]}


@app.get("/coordenadas", summary="Dirección -> coordenadas (Selenium, con caché y validación)")
def coordenadas(
    calle: str | None = None,
    municipio: str | None = None,
    cp: str | None = None,
    provincia: str | None = None,
    provincia_codigo: str | None = None,
) -> dict:
    geocodificador = get_geocodificador()
    resultado = geocodificador.buscar(calle, municipio, cp, provincia, provincia_codigo)
    geocodificador.guardar()
    if resultado is None:
        raise HTTPException(404, "No se ha podido geocodificar la dirección ni el municipio")
    return vars(resultado)


@app.get("/codigo-postal", summary="Coordenadas -> código postal (búsqueda inversa)")
def codigo_postal(latitud: float, longitud: float) -> dict[str, str]:
    geocodificador = get_geocodificador()
    cp = geocodificador.codigo_postal_inverso(latitud, longitud)
    geocodificador.guardar()
    if not cp:
        raise HTTPException(404, "Sin código postal para esas coordenadas")
    return {"codigo_postal": cp}


@app.put("/navegador", summary="Ver u ocultar la ventana del navegador del scraper")
def navegador(visible: bool) -> dict[str, bool]:
    """Lo llama la API de carga según la casilla «Ver el navegador» del formulario."""
    get_geocodificador().ver_navegador(visible)
    return {"visible": visible}


@app.get("/buscar", summary="Texto libre -> coordenadas (sin validar provincia)")
def buscar(q: str = Query(..., min_length=3, max_length=500)) -> dict[str, float]:
    geocodificador = get_geocodificador()
    punto = geocodificador.buscar_texto(" ".join(q.split()))
    geocodificador.guardar()
    if punto is None:
        raise HTTPException(404, "No se ha encontrado la dirección")
    return {"latitud": punto[0], "longitud": punto[1]}
