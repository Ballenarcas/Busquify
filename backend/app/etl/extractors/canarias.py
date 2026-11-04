from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .base import Extractor
from .formats import read_records


class CanariasExtractor(Extractor):
    """Mapping de Canarias; el formato se detecta del propio fichero."""

    fuente = "canarias"

    def extract(self, path: Path) -> Iterable[dict[str, Any]]:
        yield from read_records(path)
