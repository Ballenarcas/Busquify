"""Puertos: lo que la aplicación necesita del exterior, sin decir cómo se hace.

La infraestructura los implementa (HTTP, SQLAlchemy, IA) y las APIs (api_busqueda.py, api_carga.py) y cli.py los conectan
(composición). Los extractores y los casos de uso solo conocen estas interfaces, así que se
pueden probar con implementaciones falsas y cambiar la tecnología sin tocarlos.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from ..dominio.informe import PipelineReport


@dataclass
class Coordenadas:
    """Resultado de geocodificar: lo que devuelve el conversor de coordenadas."""

    latitud: float
    longitud: float
    codigo_postal: str | None
    precision: str  # "direccion" | "municipio"
    nota: str | None = None


class FuenteDeRegistros(Protocol):
    """Wrapper de una fuente: registros del origen en JSON (lista de diccionarios)."""

    def registros(self, fuente: str, fichero: Path | None = None) -> list[dict[str, Any]]: ...


class ConversorCoordenadas(Protocol):
    """Servicio de coordenadas: UTM -> WGS84, dirección -> coordenadas y coordenadas -> CP."""

    def utm_a_wgs84(self, x: float, y: float, huso: int) -> tuple[float, float] | None: ...

    def geocodificar(self, calle: str | None, municipio: str | None, cp: str | None,
                     provincia: str | None, provincia_codigo: str | None) -> Coordenadas | None: ...

    def codigo_postal(self, latitud: float, longitud: float) -> str | None: ...


class ClasificadorAmbito(Protocol):
    """Elige el ámbito de una entidad (Catalunya no lo trae) entre los 12 del esquema global."""

    disponible: bool
    por_defecto: str
    modelo: str | None

    def ambito(self, nombre: str, naturalesa: str | None) -> str | None: ...

    def clasificar(self, entidades: list[dict[str, str | None]]) -> int: ...


class Almacen(Protocol):
    """Almacén de datos (esquema global) e historial de cargas."""

    def iniciar_carga(self, fuente: str, fichero: str) -> int: ...

    def guardar_entidad(self, entidad: dict[str, Any]) -> str: ...

    def deshacer(self) -> None: ...

    def terminar_carga(self, ejecucion_id: int, informe: PipelineReport, estado: str) -> None: ...

    def buscar(self, filtros: dict[str, Any], pagina: int, tamano: int) -> tuple[int, list[Any]]: ...

    def buscar_con_coordenadas(self, filtros: dict[str, Any], limite: int) -> list[Any]: ...

    def historial(self, limite: int) -> list[Any]: ...

    def borrar_todo(self) -> dict[str, int]: ...
