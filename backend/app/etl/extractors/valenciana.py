from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .base import Extractor
from .formats import read_records


class ValencianaExtractor(Extractor):
    """Mapping de la Comunitat Valenciana; el formato se detecta del fichero."""

    fuente = "valenciana"

    def extract(self, path: Path) -> Iterable[dict[str, Any]]:
        yield from read_records(path)
