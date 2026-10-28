from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .base import Extractor
from .formats import iter_csv_records


class ValencianaExtractor(Extractor):
    """CSV/TSV: detecta codificación y delimitador."""

    fuente = "valenciana"

    def extract(self, path: Path) -> Iterable[dict[str, Any]]:
        yield from iter_csv_records(path)
