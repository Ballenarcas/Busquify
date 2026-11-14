import xml.etree.ElementTree as ET

from .base import Wrapper


class CatalunyaWrapper(Wrapper):
    fuente = "catalunya"

    def a_json(self, path):
        raiz = ET.parse(path).getroot()
        return [
            {campo.tag: (campo.text or "").strip() or None for campo in entitat}
            for entitat in raiz.findall("entitat")
        ]