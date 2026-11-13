"""Wrappers REST: cada fuente expone sus registros en JSON (su "API de búsqueda").

La lectura reutiliza ``app.etl.extractors.formats`` (codificación, delimitador,
namespaces, envoltorios JSON), de modo que el extractor ya no toca ficheros.
"""

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query

from ..config import get_settings
from ..etl.extractors.formats import read_records

SUFIJOS = {".json", ".jsonl", ".ndjson", ".xml", ".csv", ".tsv", ".txt"}
_MARCA_TEMPORAL = re.compile(r"^\d{14}_")
_RECORD_TAGS = {"catalunya": ("entitat", "registre", "ongd", "row", "item", "registro")}


def dataset_por_defecto(fuente: str, raiz: Path) -> Path | None:
    """Primer fichero válido de ``data/raw/{fuente}``.

    Se priorizan los nombres estables frente a las copias con marca temporal.
    """

    carpeta = raiz / fuente
    if not carpeta.is_dir():
        return None
    candidatos = sorted(
        path for path in carpeta.iterdir() if path.is_file() and path.suffix.lower() in SUFIJOS
    )
    estables = [path for path in candidatos if not _MARCA_TEMPORAL.match(path.name)]
    return (estables or candidatos or [None])[0]


@lru_cache(maxsize=8)
def _leer(fuente: str, path: str, mtime: float) -> list[dict[str, Any]]:
    # mtime en la clave: si el fichero cambia se vuelve a leer.
    return list(read_records(Path(path), record_tags=_RECORD_TAGS.get(fuente, ())))


def _resolver(fuente: str, fichero: str | None) -> Path:
    settings = get_settings()
    if fichero is None:
        path = dataset_por_defecto(fuente, settings.raw_data_dir)
        if path is None:
            raise HTTPException(404, f"No hay dataset en data/raw/{fuente}")
        return path
    path = Path(fichero).resolve()
    if not any(path.is_relative_to(raiz.resolve()) for raiz in settings.wrapper_roots):
        raise HTTPException(403, f"Fichero fuera de las carpetas permitidas: {fichero}")
    if not path.is_file():
        raise HTTPException(404, f"No existe el fichero: {fichero}")
    return path


def crear_app(fuente: str, nombre: str, formato: str) -> FastAPI:
    app = FastAPI(
        title=nombre,
        description=f"Wrapper de la fuente {fuente}: lee el {formato} original y lo sirve como JSON.",
    )

    @app.get("/registros", summary="Registros de la fuente en JSON (paginados)")
    def registros(
        fichero: str | None = Query(None, description="Ruta del dataset; por defecto el de data/raw"),
        offset: int = Query(0, ge=0),
        limit: int = Query(500, ge=1, le=5000),
    ) -> dict[str, Any]:
        path = _resolver(fuente, fichero)
        try:
            filas = _leer(fuente, str(path), path.stat().st_mtime)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {
            "fuente": fuente,
            "fichero": str(path),
            "total": len(filas),
            "offset": offset,
            "limit": limit,
            "registros": filas[offset : offset + limit],
        }

    return app
