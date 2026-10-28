from abc import ABC, abstractmethod
from typing import Any

import httpx


class Wrapper(ABC):
    fuente: str
    endpoint: str | None = None
    timeout: float = 15.0

    def __init__(self, endpoint: str | None = None) -> None:
        self.endpoint = endpoint or self.endpoint

    def _get(self, params: dict[str, Any]) -> Any:
        if not self.endpoint:
            raise NotImplementedError(
                f"Wrapper {self.fuente}: configure el endpoint de la fuente y complete la extracción"
            )
        response = httpx.get(self.endpoint, params=params, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    @abstractmethod
    def search(self, **filters: Any) -> list[dict[str, Any]]:
        raise NotImplementedError
