import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .base import Extractor


class CanariasExtractor(Extractor):
    fuente = "canarias"

    def extract(self, path: Path) -> Iterable[dict[str, Any]]:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(payload, list):
            rows = payload
        elif isinstance(payload, dict):
            rows = self._find_records(payload)
        else:
            raise ValueError("El JSON de Canarias no contiene una lista de registros")
        for row in rows:
            if isinstance(row, dict):
                yield row

    @staticmethod
    def _find_records(payload: dict[str, Any]) -> list[Any]:
        for key in ("data", "items", "results", "registros", "entidades", "rows"):
            value = payload.get(key)
            if isinstance(value, list):
                return value
        for value in payload.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                return value
        return [payload]
