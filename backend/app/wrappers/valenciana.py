from typing import Any

from .base import Wrapper


class ValencianaWrapper(Wrapper):
    fuente = "valenciana"

    def search(self, **filters: Any) -> list[dict[str, Any]]:
        raise NotImplementedError(
            "TODO: implementar el wrapper de Centros Inclusivos de la Comunitat Valenciana"
        )
