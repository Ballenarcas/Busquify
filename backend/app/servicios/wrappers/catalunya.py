"""Wrapper_CAT: XML de Catalunya -> JSON. Un diccionario por cada <entitat>, con las etiquetas hijas
como claves y sus textos como valores, sin interpretarlos."""

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from . import crear_app


def leer_catalunya(path: Path) -> list[dict[str, Any]]:
    raiz = ET.parse(path).getroot()
    return [
        {campo.tag: (campo.text or "").strip() or None for campo in entitat}
        for entitat in raiz.findall("entitat")
    ]


app = crear_app("catalunya", "Wrapper_CAT", "XML", leer_catalunya)
