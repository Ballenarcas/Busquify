import xml.etree.ElementTree as ET
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .base import Extractor


class CatalunyaExtractor(Extractor):
    fuente = "catalunya"
    record_tags = ("entitat", "registre", "ongd", "row", "item", "registro")

    def extract(self, path: Path) -> Iterable[dict[str, Any]]:
        root = ET.parse(path).getroot()
        for element in self._select_records(root):
            row = self._flatten(element)
            if row:
                yield row

    def _select_records(self, root: ET.Element) -> list[ET.Element]:
        for tag in self.record_tags:
            found = root.findall(f".//{tag}")
            if found:
                return found
        children = list(root)
        if children and all(len(child) > 0 for child in children):
            return children
        return children or [root]

    @staticmethod
    def _flatten(element: ET.Element) -> dict[str, Any]:
        row: dict[str, Any] = {}
        for key, value in element.attrib.items():
            row.setdefault(key.split("}")[-1], value)
        for child in element.iter():
            if child is element:
                continue
            text = (child.text or "").strip()
            if not text:
                continue
            row.setdefault(child.tag.split("}")[-1], text)
        return row
