import csv
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .base import Extractor


class ValencianaExtractor(Extractor):
    fuente = "valenciana"

    def extract(self, path: Path) -> Iterable[dict[str, Any]]:
        text = None
        for encoding in ("utf-8-sig", "utf-8", "latin-1"):
            try:
                text = path.read_text(encoding=encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError("No se pudo decodificar el CSV de la Comunitat Valenciana")

        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;|\t")
        except csv.Error:
            dialect = csv.excel

        for row in csv.DictReader(text.splitlines(), dialect=dialect):
            yield {
                key.strip(): value.strip() if isinstance(value, str) else value
                for key, value in row.items()
                if key is not None
            }
