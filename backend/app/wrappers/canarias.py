import json

from .base import Wrapper


class CanariasWrapper(Wrapper):
    """La fuente ya es JSON: el wrapper solo comprueba que es una lista de objetos."""

    fuente = "canarias"

    def a_json(self, path):
        with open(path, encoding="utf-8-sig") as f:
            datos = json.load(f)
        if not isinstance(datos, list) or not all(isinstance(r, dict) for r in datos):
            raise ValueError("El JSON de Canarias debe ser una lista de objetos")
        return datos
