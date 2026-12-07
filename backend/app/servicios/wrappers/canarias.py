"""Wrapper_CAN: la fuente de Canarias ya es JSON. Solo se comprueba que es una lista de objetos y se
sirve tal cual (mismos campos y valores que el origen)."""

import json
from pathlib import Path
from typing import Any

from . import crear_app


def leer_canarias(path: Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8-sig") as f:
        datos = json.load(f)
    if not isinstance(datos, list) or not all(isinstance(r, dict) for r in datos):
        raise ValueError("El JSON de Canarias debe ser una lista de objetos")
    return datos


app = crear_app("canarias", "Wrapper_CAN", "JSON", leer_canarias)
