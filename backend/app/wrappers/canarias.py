from typing import Any

from .base import Wrapper


class CanariasWrapper(Wrapper):
    fuente = "canarias"

    def search(self, **filters: Any) -> list[dict[str, Any]]:
        raise NotImplementedError(
            "TODO: implementar el wrapper del Registro Regional de Entidades Colaboradoras de Canarias"
        )
