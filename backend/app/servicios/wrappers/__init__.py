"""Wrappers: un servicio REST por fuente con su "API de búsqueda" (diagrama de arquitectura).

GET /registros devuelve los registros de la fuente en JSON, paginados. Sin `fichero`, sirve el
dataset de la fuente en data/raw/; con `fichero`, uno de las carpetas permitidas (WRAPPER_ROOTS).
Los wrappers de Canarias y Catalunya, cuyas fuentes no traen coordenadas, las piden al conversor
de coordenadas por HTTP y las añaden a cada registro en `_coordenadas`.
"""

from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query

from ...config import get_settings

# Dataset de cada fuente dentro de RAW_DATA_DIR. Los ficheros de evaluación se dejan con estos nombres.
DATASETS = {
    "canarias": "canarias/datos-abiertos-csv-segundo-trimestre26.json",
    "catalunya": "catalunya/Entitats_ONGD_pretty.xml",
    "valenciana": "valenciana/entidades_CV.csv",
}


def resolver(fuente: str, fichero: str | None) -> Path:
    settings = get_settings()
    if fichero is None:
        path = settings.raw_data_dir / DATASETS[fuente]
    else:
        path = Path(fichero).resolve()
        raices = [settings.raw_data_dir, *settings.wrapper_roots]
        if not any(path.is_relative_to(Path(r).resolve()) for r in raices):
            raise HTTPException(403, f"Fichero fuera de las carpetas permitidas: {fichero}")
    if not path.is_file():
        raise HTTPException(404, f"No existe el fichero: {path}")
    return path


def _con_coordenadas(fuente: str, registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pide al conversor (HTTP) las coordenadas de cada registro y las añade en '_coordenadas'."""
    from ...aplicacion.extractores import get_extractor
    from ...infraestructura.http import ConversorHTTP

    extractor, conversor = get_extractor(fuente), ConversorHTTP()
    for registro in registros:
        datos = extractor.datos_geocodificacion(registro)
        try:
            resultado = conversor.geocodificar(**datos) if datos else None
        except Exception:  # noqa: BLE001 - conversor caído: el extractor lo informa como sin coordenadas
            resultado = None
        registro["_coordenadas"] = vars(resultado) if resultado else None
    return registros


def crear_app(fuente: str, nombre: str, formato: str, lector: Callable[[Path], list[dict[str, Any]]],
              coordenadas: bool) -> FastAPI:
    app = FastAPI(
        title=nombre,
        description=f"Wrapper de {fuente}: lee el {formato} original y lo sirve como JSON"
        + (" con las coordenadas del conversor." if coordenadas else "."),
    )

    @lru_cache(maxsize=8)
    def leer(path: str, mtime: float) -> list[dict[str, Any]]:
        # mtime en la clave: si el fichero cambia se vuelve a leer (y a geocodificar).
        registros = lector(Path(path))
        return _con_coordenadas(fuente, registros) if coordenadas else registros

    @app.get("/registros", summary=f"API de búsqueda: registros de {fuente} en JSON")
    def registros(
        fichero: str | None = Query(None, description="Ruta del fichero; por defecto, el dataset de data/raw"),
        offset: int = Query(0, ge=0),
        limit: int = Query(500, ge=1, le=5000),
    ) -> dict[str, Any]:
        path = resolver(fuente, fichero)
        try:
            filas = leer(str(path), path.stat().st_mtime)
        except (ValueError, OSError) as exc:
            raise HTTPException(422, f"No se pudo leer el fichero: {exc}") from exc
        except Exception as exc:  # noqa: BLE001 - XML o JSON mal formados
            raise HTTPException(422, f"No se pudo leer el fichero: {exc}") from exc
        return {"fuente": fuente, "fichero": str(path), "total": len(filas), "offset": offset,
                "limit": limit, "registros": filas[offset:offset + limit]}

    return app
