from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .base import Extractor
from .formats import read_records


class CatalunyaExtractor(Extractor):
    """Mapping de Catalunya; el formato se detecta del propio fichero."""

    fuente = "catalunya"
    record_tags = ("entitat", "registre", "ongd", "row", "item", "registro")

    def extract(self, path: Path) -> Iterable[dict[str, Any]]:
        yield from read_records(path, record_tags=self.record_tags)
