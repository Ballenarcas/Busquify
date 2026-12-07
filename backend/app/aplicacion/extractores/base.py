from abc import ABC, abstractmethod
from collections import defaultdict
from typing import Any

from ...dominio import normalizacion as comun
from ...dominio.informe import PipelineReport
from ..puertos import ClasificadorAmbito, Coordenadas, ConversorCoordenadas


class Extractor(ABC):
    """Extractor de una fuente: transformación SEMÁNTICA de los registros JSON que sirve su wrapper.

    Cada extractor contiene el mapping de su fuente (docs/mappings/mapping_*.docx). No lee ficheros
    (eso es el wrapper) ni sabe de HTTP, Selenium o IA: usa los puertos que recibe al crearse.
    """

    fuente: str

    def __init__(self, conversor: ConversorCoordenadas | None = None,
                 clasificador: ClasificadorAmbito | None = None) -> None:
        self.conversor = conversor
        self.clasificador = clasificador

    def clave(self, registro: dict[str, Any]) -> str | None:
        """Clave del registro en la fuente. Sirve para detectar duplicados y recargas."""
        return None

    def preparar(self, registros: list[dict[str, Any]], informe: PipelineReport) -> list[dict[str, Any]]:
        """Detecta registros repetidos (misma clave) dentro del fichero.

        Por defecto se queda con la primera aparición y avisa. Canarias lo sobrescribe para fusionar.
        """
        grupos: dict[str, list[dict[str, Any]]] = defaultdict(list)
        sin_clave: list[dict[str, Any]] = []
        for registro in registros:
            k = self.clave(registro)
            (grupos[k] if k else sin_clave).append(registro)

        resultado = []
        for k, filas in grupos.items():
            if len(filas) > 1:
                identicas = all(f == filas[0] for f in filas)
                informe.add(
                    mensaje=f"Duplicado: {len(filas)} registros con la misma clave"
                    + (" (idénticos)" if identicas else " (con datos distintos)")
                    + ": se conserva el primero",
                    severidad="aviso", source_id=k, campo="duplicado",
                )
            resultado.append(filas[0])
        return resultado + sin_clave

    @abstractmethod
    def extraer(self, registro: dict[str, Any], informe: PipelineReport) -> dict[str, Any] | None:
        """Devuelve la entidad para el almacén, o None si el registro es erróneo (con su incidencia)."""
        raise NotImplementedError

    def datos_geocodificacion(self, registro: dict[str, Any]) -> dict[str, str | None] | None:
        """Lo que el extractor envía al conversor para geocodificar un registro (fuentes sin coordenadas).

        Calle, municipio, CP y provincia ya interpretados con el mapping de la fuente, para que el
        conversor reciba la dirección limpia. None si la fuente trae sus coordenadas (CV).
        """
        return None

    # ------------------------------------------------------------ coordenadas
    @staticmethod
    def _incidencias_de(inc: comun.Incidencias, resultado: Coordenadas | None,
                        municipio: str | None) -> tuple[float | None, float | None, str | None]:
        if resultado is None:
            inc.aviso("coordenadas", "No se ha podido geocodificar la dirección ni el municipio: sin coordenadas")
            return None, None, None
        if resultado.nota:
            inc.aviso("coordenadas", resultado.nota)
        if resultado.precision == "municipio":
            inc.aviso("coordenadas", f"Dirección no encontrada: coordenadas aproximadas del municipio '{municipio}'")
        # El CP de una búsqueda por municipio es el de su centro: solo se usa si se encontró la dirección.
        cp = resultado.codigo_postal if resultado.precision == "direccion" else None
        return resultado.latitud, resultado.longitud, cp

    def coordenadas_del_conversor(self, inc: comun.Incidencias, registro: dict[str, Any],
                                  municipio: str | None) -> tuple[float | None, float | None, str | None]:
        """CAN y CAT: el origen no trae coordenadas, se piden al conversor (servicio HTTP aparte)."""
        datos = self.datos_geocodificacion(registro)
        resultado = None
        if datos and self.conversor is not None:
            try:
                resultado = self.conversor.geocodificar(**datos)
            except Exception as exc:  # noqa: BLE001 - conversor caído: la carga sigue
                inc.aviso("coordenadas", f"Conversor de coordenadas no disponible ({exc})")
                return None, None, None
        return self._incidencias_de(inc, resultado, municipio)

    def geolocalizar(self, inc: comun.Incidencias, direccion: str | None, municipio: str | None,
                     cp: str | None, provincia_codigo: str | None) -> tuple[float | None, float | None, str | None]:
        """Pide al conversor las coordenadas de una dirección (CV, cuando las del origen no sirven)."""
        resultado = None
        if self.conversor is not None:
            try:
                resultado = self.conversor.geocodificar(
                    comun.calle_para_geocodificar(direccion), municipio, cp,
                    comun.PROVINCIAS.get(provincia_codigo or ""), provincia_codigo,
                )
            except Exception as exc:  # noqa: BLE001 - conversor caído: la carga sigue
                inc.aviso("coordenadas", f"Conversor de coordenadas no disponible ({exc})")
                return None, None, None
        return self._incidencias_de(inc, resultado, municipio)

    def codigo_postal_por_coordenadas(self, inc: comun.Incidencias, latitud: float | None,
                                      longitud: float | None, provincia_codigo: str | None) -> str | None:
        """CP por geocodificación inversa (CV). Se descarta si no es de la provincia del registro."""
        if latitud is None or longitud is None:
            return None
        cp = None
        if self.conversor is not None:
            try:
                cp = self.conversor.codigo_postal(latitud, longitud)
            except Exception as exc:  # noqa: BLE001
                inc.aviso("codigo_postal", f"Conversor de coordenadas no disponible ({exc})")
                return None
        if not cp:
            inc.aviso("codigo_postal", "Sin CP: la geocodificación inversa no lo ha encontrado")
            return None
        if provincia_codigo and cp[:2] != provincia_codigo:
            inc.aviso("codigo_postal", f"La geocodificación inversa devuelve el CP '{cp}', de otra provincia: se descarta")
            return None
        inc.aviso("codigo_postal", f"CP '{cp}' obtenido por geocodificación inversa de las coordenadas")
        return cp
