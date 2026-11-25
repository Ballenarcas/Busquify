from ..puertos import ClasificadorAmbito, ConversorCoordenadas
from .base import Extractor
from .canarias import CanariasExtractor
from .catalunya import CatalunyaExtractor
from .valenciana import ValencianaExtractor

_EXTRACTORS: dict[str, type[Extractor]] = {
    "canarias": CanariasExtractor,
    "catalunya": CatalunyaExtractor,
    "valenciana": ValencianaExtractor,
}


def get_extractor(fuente: str, conversor: ConversorCoordenadas | None = None,
                  clasificador: ClasificadorAmbito | None = None) -> Extractor:
    try:
        return _EXTRACTORS[fuente.lower()](conversor, clasificador)
    except KeyError as exc:
        raise ValueError(f"No hay extractor para la fuente '{fuente}'") from exc


__all__ = [
    "Extractor",
    "CanariasExtractor",
    "CatalunyaExtractor",
    "ValencianaExtractor",
    "get_extractor",
]
