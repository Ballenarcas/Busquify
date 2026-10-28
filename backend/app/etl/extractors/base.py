from abc import ABC, abstractmethod
from collections.abc import Iterable
from pathlib import Path
from typing import Any


class Extractor(ABC):
    fuente: str

    @abstractmethod
    def extract(self, path: Path) -> Iterable[dict[str, Any]]:
        raise NotImplementedError
