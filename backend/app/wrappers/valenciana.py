import csv

from .base import Wrapper


class ValencianaWrapper(Wrapper):
    fuente = "valenciana"

    def a_json(self, path):
        with open(path, encoding="utf-8-sig", newline="") as f:
            return [
                {k: (v or "").strip() or None for k, v in fila.items()}
                for fila in csv.DictReader(f, delimiter=",")
            ]