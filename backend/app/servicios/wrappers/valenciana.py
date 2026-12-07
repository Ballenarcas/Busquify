"""Wrapper_CV: CSV de la Comunitat Valenciana -> JSON. Un diccionario por fila (columna -> valor);
las celdas vacías pasan a None. No se interpretan los valores."""

import csv
from pathlib import Path
from typing import Any

from . import crear_app


def leer_valenciana(path: Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [
            {k: (v or "").strip() or None for k, v in fila.items()}
            for fila in csv.DictReader(f, delimiter=",")
        ]


app = crear_app("valenciana", "Wrapper_CV", "CSV", leer_valenciana)
