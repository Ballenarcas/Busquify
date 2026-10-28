from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .base import Extractor
from .formats import iter_xml_records


class CatalunyaExtractor(Extractor):
    """XML: selecciona los registros por etiqueta e ignora namespaces."""

    fuente = "catalunya"
    record_tags = ("entitat", "registre", "ongd", "row", "item", "registro")

    def extract(self, path: Path) -> Iterable[dict[str, Any]]:
        yield from iter_xml_records(path, record_tags=self.record_tags)
