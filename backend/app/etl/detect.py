"""Detección de la fuente de un dataset por su esquema.

Permite cargar un fichero nuevo sin indicar de qué administración procede: se
compara su cabecera con los alias de cada mapping. Los alias compartidos por
varias fuentes pesan menos que los exclusivos, de modo que una columna como
``n_mero_registre`` identifica Catalunya y ``ni_centro`` identifica la Comunitat
Valenciana.
"""

from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .extractors.formats import read_records
from .keys import normalize_key
from .mappings import MAPPINGS


def _pesos() -> dict[str, dict[str, float]]:
    por_fuente: dict[str, set[str]] = {
        fuente: {
            normalize_key(alias)
            for aliases in mapping.values()
            for alias in aliases
        }
        for fuente, mapping in MAPPINGS.items()
    }
    apariciones: dict[str, int] = {}
    for claves in por_fuente.values():
        for clave in claves:
            apariciones[clave] = apariciones.get(clave, 0) + 1
    return {
        fuente: {clave: 1 / apariciones[clave] for clave in claves}
        for fuente, claves in por_fuente.items()
    }


_PESOS = _pesos()


def detect_fuente(path: Path, muestra: int = 25) -> str:
    """Devuelve la fuente cuyo mapping encaja mejor con las primeras filas."""

    filas: list[dict[str, Any]] = []
    for row in read_records(path):
        filas.append(row)
        if len(filas) >= muestra:
            break
    return detect_fuente_desde_filas(filas)


def detect_fuente_desde_filas(rows: Iterable[dict[str, Any]]) -> str:
    puntuaciones = {fuente: 0.0 for fuente in MAPPINGS}
    filas = 0
    for row in rows:
        filas += 1
        claves = {
            normalize_key(key)
            for key, value in row.items()
            if key is not None and str(value).strip()
        }
        for fuente, pesos in _PESOS.items():
            puntuaciones[fuente] += sum(pesos.get(clave, 0.0) for clave in claves)

    if filas == 0 or max(puntuaciones.values(), default=0.0) == 0:
        raise ValueError(
            "No se pudo detectar la fuente del dataset: ninguna cabecera coincide con los mappings"
        )

    ordenadas = sorted(puntuaciones.items(), key=lambda item: item[1], reverse=True)
    (mejor, maxima), (segunda, siguiente) = ordenadas[0], ordenadas[1]
    if siguiente and abs(maxima - siguiente) < 1e-9:
        raise ValueError(
            "Dataset ambiguo: encaja igual de bien con "
            f"{mejor} y {segunda}. Indica la fuente con --fuente"
        )
    return mejor
