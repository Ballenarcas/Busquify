"""Clientes HTTP de los servicios del diagrama: wrappers de las fuentes y conversor de coordenadas.

Implementan los puertos FuenteDeRegistros y ConversorCoordenadas de la aplicación.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from ..aplicacion.puertos import Coordenadas
from ..config import get_settings

PAGINA = 500


@lru_cache
def cliente_conversor() -> httpx.Client:
    # Un único cliente reutilizado: crear uno por petición multiplica el tiempo de carga.
    return httpx.Client(base_url=get_settings().conversor_url, timeout=120.0)


@lru_cache
def cliente_wrapper(fuente: str) -> httpx.Client:
    return httpx.Client(base_url=get_settings().wrapper_urls[fuente], timeout=600.0)


class ConversorHTTP:
    """Puerto ConversorCoordenadas sobre el servicio HTTP del conversor."""

    def _get(self, ruta: str, params: dict[str, Any]) -> dict | None:
        respuesta = cliente_conversor().get(ruta, params={k: v for k, v in params.items() if v is not None})
        if respuesta.status_code in (404, 422):
            return None
        respuesta.raise_for_status()
        return respuesta.json()

    def utm_a_wgs84(self, x: float, y: float, huso: int) -> tuple[float, float] | None:
        datos = self._get("/utm", {"x": x, "y": y, "huso": huso})
        return (datos["latitud"], datos["longitud"]) if datos else None

    def geocodificar(self, calle, municipio, cp, provincia, provincia_codigo) -> Coordenadas | None:
        datos = self._get("/coordenadas", {"calle": calle, "municipio": municipio, "cp": cp,
                                           "provincia": provincia, "provincia_codigo": provincia_codigo})
        return Coordenadas(**datos) if datos else None

    @staticmethod
    def ver_navegador(visible: bool) -> None:
        """Pide al conversor que muestre (o no) la ventana del navegador mientras hace scraping."""
        cliente_conversor().put("/navegador", params={"visible": visible}).raise_for_status()

    def codigo_postal(self, latitud: float, longitud: float) -> str | None:
        datos = self._get("/codigo-postal", {"latitud": latitud, "longitud": longitud})
        return datos["codigo_postal"] if datos else None


class WrappersHTTP:
    """Puerto FuenteDeRegistros: pide los registros (JSON) al wrapper REST de la fuente.

    Sin fichero, el wrapper sirve su propio dataset (GET, paginado). Con fichero, se le ENVÍA el
    contenido (POST): el wrapper puede estar en otro servidor, sin acceso al disco de la API de carga.
    """

    def registros(self, fuente: str, fichero: Path | None = None) -> list[dict[str, Any]]:
        cliente = cliente_wrapper(fuente)
        try:
            if fichero is not None:
                with open(fichero, "rb") as f:
                    return self._json(cliente.post("/registros", files={"file": (Path(fichero).name, f)}))["registros"]
            params: dict[str, Any] = {"offset": 0, "limit": PAGINA}
            resultado: list[dict[str, Any]] = []
            while True:
                pagina = self._json(cliente.get("/registros", params=params))
                resultado.extend(pagina["registros"])
                params["offset"] += len(pagina["registros"])
                if not pagina["registros"] or params["offset"] >= pagina["total"]:
                    return resultado
        except httpx.ConnectError as exc:
            raise RuntimeError(f"Wrapper de {fuente} no disponible en {cliente.base_url}: "
                               "arranca los servicios con `python -m app.lanzador`") from exc

    @staticmethod
    def _json(respuesta: httpx.Response) -> dict[str, Any]:
        if respuesta.status_code >= 400:
            detalle = respuesta.json().get("detail", respuesta.text) if respuesta.headers.get(
                "content-type", "").startswith("application/json") else respuesta.text
            raise ValueError(detalle)
        return respuesta.json()
