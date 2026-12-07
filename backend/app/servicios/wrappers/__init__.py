"""Wrappers: un servicio REST por fuente (diagrama de arquitectura), como si cada uno estuviera en
un servidor distinto. Solo hacen la transformación SINTÁCTICA: formato de origen -> JSON.

- GET  /registros   los registros del dataset de la fuente (en el disco del propio wrapper,
                    data/raw/), en JSON y paginados.
- POST /registros   los registros de un fichero que se le envía (multipart), en JSON. Así la API de
                    carga puede cargar un fichero subido sin compartir disco con el wrapper.

No geocodifican ni interpretan valores: eso lo hace el extractor de la API de carga.
"""

import tempfile
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile

from ...config import get_settings

# Dataset de cada fuente dentro de RAW_DATA_DIR. Los ficheros de evaluación se dejan con estos nombres.
DATASETS = {
    "canarias": "canarias/datos-abiertos-csv-segundo-trimestre26.json",
    "catalunya": "catalunya/Entitats_ONGD_pretty.xml",
    "valenciana": "valenciana/entidades_CV.csv",
}


def dataset(fuente: str) -> Path:
    path = get_settings().raw_data_dir / DATASETS[fuente]
    if not path.is_file():
        raise HTTPException(404, f"No existe el dataset de {fuente}: {path}")
    return path


def crear_app(fuente: str, nombre: str, formato: str, lector: Callable[[Path], list[dict[str, Any]]]) -> FastAPI:
    app = FastAPI(
        title=nombre,
        description=f"Wrapper de {fuente}: lee el {formato} original y lo sirve como JSON, con los "
                    "mismos campos y valores que el origen.",
    )

    def _leer(path: Path) -> list[dict[str, Any]]:
        try:
            return lector(path)
        except Exception as exc:  # noqa: BLE001 - CSV, XML o JSON mal formados
            raise HTTPException(422, f"No se pudo leer el fichero: {exc}") from exc

    @lru_cache(maxsize=4)
    def _leer_dataset(path: str, mtime: float) -> list[dict[str, Any]]:
        # mtime en la clave: si el fichero cambia se vuelve a leer.
        return _leer(Path(path))

    @app.get("/registros", summary=f"Registros del dataset de {fuente} en JSON (paginados)")
    def registros(
        offset: int = Query(0, ge=0),
        limit: int = Query(500, ge=1, le=5000),
    ) -> dict[str, Any]:
        path = dataset(fuente)
        filas = _leer_dataset(str(path), path.stat().st_mtime)
        return {"fuente": fuente, "fichero": path.name, "total": len(filas), "offset": offset,
                "limit": limit, "registros": filas[offset:offset + limit]}

    @app.post("/registros", summary=f"Registros de un fichero {formato} enviado, en JSON")
    def registros_de_fichero(file: UploadFile = File(..., description=f"Fichero {formato} de {fuente}")) -> dict[str, Any]:
        sufijo = Path(file.filename or "").suffix
        with tempfile.TemporaryDirectory() as carpeta:
            path = Path(carpeta) / f"fichero{sufijo}"
            path.write_bytes(file.file.read())
            filas = _leer(path)
        return {"fuente": fuente, "fichero": file.filename, "total": len(filas), "offset": 0,
                "limit": len(filas), "registros": filas}

    return app
