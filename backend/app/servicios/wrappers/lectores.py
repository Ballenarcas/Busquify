"""Transformación SINTÁCTICA de cada fuente: formato de origen -> lista de diccionarios (JSON).

No interpreta ni limpia valores: devuelve los mismos campos y valores que el origen
(un `_U` de Canarias sigue siendo `_U`; eso lo decide el extractor).
"""

import csv
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


def leer_canarias(path: Path) -> list[dict[str, Any]]:
    """La fuente ya es JSON: solo se comprueba que es una lista de objetos."""
    with open(path, encoding="utf-8-sig") as f:
        datos = json.load(f)
    if not isinstance(datos, list) or not all(isinstance(r, dict) for r in datos):
        raise ValueError("El JSON de Canarias debe ser una lista de objetos")
    return datos


def leer_catalunya(path: Path) -> list[dict[str, Any]]:
    """XML: un diccionario por cada <entitat>, con las etiquetas hijas como claves."""
    raiz = ET.parse(path).getroot()
    return [
        {campo.tag: (campo.text or "").strip() or None for campo in entitat}
        for entitat in raiz.findall("entitat")
    ]


def leer_valenciana(path: Path) -> list[dict[str, Any]]:
    """CSV: un diccionario por fila (columna -> valor); las celdas vacías pasan a None."""
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [
            {k: (v or "").strip() or None for k, v in fila.items()}
            for fila in csv.DictReader(f, delimiter=",")
        ]
