from typing import Any

from .base import Wrapper


class CatalunyaWrapper(Wrapper):
    fuente = "catalunya"

    def search(self, **filters: Any) -> list[dict[str, Any]]:
        raise NotImplementedError(
            "TODO: implementar el wrapper del Registre d'ONGD de Catalunya"
        )
