from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .base import Extractor
from .formats import iter_json_records


class CanariasExtractor(Extractor):
    """JSON: lista, objeto envoltorio o JSON Lines."""

    fuente = "canarias"

    def extract(self, path: Path) -> Iterable[dict[str, Any]]:
        yield from iter_json_records(path)
