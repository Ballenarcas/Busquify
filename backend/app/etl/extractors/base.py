from abc import ABC, abstractmethod
from collections import defaultdict
from pathlib import Path
from typing import Any

from ..report import PipelineReport


class Extractor(ABC):
    """Extractor de una fuente: carga su fichero y aplica el mapping al esquema global.

    1. `cargar`: lee el fichero de origen (CSV, XML o JSON) como lista de diccionarios,
       con los mismos campos y valores del origen (sin interpretarlos).
    2. `extraer`: transformación SEMÁNTICA de cada registro -> entidad del esquema global
       (ver docs/mappings/mapping_*.docx).
    """

    fuente: str

    @abstractmethod
    def cargar(self, path: Path) -> list[dict[str, Any]]:
        """Lee el fichero de la fuente y devuelve sus registros como lista de diccionarios."""
        raise NotImplementedError

    def clave(self, registro: dict[str, Any]) -> str | None:
        """Clave del registro en la fuente. Sirve para detectar duplicados y recargas."""
        return None

    def preparar(self, registros: list[dict[str, Any]], informe: PipelineReport) -> list[dict[str, Any]]:
        """Detecta registros repetidos (misma clave) dentro del fichero.

        Por defecto se queda con la primera aparición y avisa. Canarias lo sobrescribe para fusionar.
        """
        grupos: dict[str, list[dict[str, Any]]] = defaultdict(list)
        sin_clave: list[dict[str, Any]] = []
        for registro in registros:
            k = self.clave(registro)
            (grupos[k] if k else sin_clave).append(registro)

        resultado = []
        for k, filas in grupos.items():
            if len(filas) > 1:
                identicas = all(f == filas[0] for f in filas)
                informe.add(
                    mensaje=f"{len(filas)} registros con la misma clave"
                    + (" (idénticos)" if identicas else " (con datos distintos)")
                    + ": se conserva el primero",
                    severidad="aviso", source_id=k, campo="duplicado",
                )
            resultado.append(filas[0])
        return resultado + sin_clave

    @abstractmethod
    def extraer(self, registro: dict[str, Any], informe: PipelineReport) -> dict[str, Any] | None:
        """Devuelve la entidad para el loader, o None si el registro es erróneo (con su incidencia)."""
        raise NotImplementedError
