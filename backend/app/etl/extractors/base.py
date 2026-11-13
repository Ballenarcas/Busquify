from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx

from ...config import get_settings

PAGINA = 500


def cliente_wrapper(fuente: str) -> httpx.Client:
    return httpx.Client(base_url=get_settings().wrapper_urls[fuente], timeout=60.0)


class Extractor:
    """Pide los registros al wrapper REST de la fuente; no lee ficheros."""

    fuente: str

    def extract(self, path: Path | None = None) -> Iterator[dict[str, Any]]:
        params: dict[str, Any] = {"offset": 0, "limit": PAGINA}
        if path is not None:
            params["fichero"] = str(Path(path).resolve())
        with cliente_wrapper(self.fuente) as client:
            while True:
                try:
                    respuesta = client.get("/registros", params=params)
                except httpx.ConnectError as exc:
                    raise RuntimeError(
                        f"Wrapper de {self.fuente} no disponible en {client.base_url}: "
                        "arranca los servicios con `python -m app.servicios`"
                    ) from exc
                if respuesta.status_code >= 400:
                    raise ValueError(respuesta.json().get("detail", respuesta.text))
                pagina = respuesta.json()
                yield from pagina["registros"]
                params["offset"] += len(pagina["registros"])
                if not pagina["registros"] or params["offset"] >= pagina["total"]:
                    return
