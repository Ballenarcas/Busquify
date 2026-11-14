from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any


class Wrapper(ABC):
    """Transformación SINTÁCTICA: formato de origen -> JSON (lista de diccionarios).

    No interpreta ni limpia los valores: devuelve los mismos campos y valores que el origen.
    """

    fuente: str

    @abstractmethod
    def a_json(self, path: Path) -> list[dict[str, Any]]:
        raise NotImplementedError
