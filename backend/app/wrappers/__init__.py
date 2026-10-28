from .base import Wrapper
from .canarias import CanariasWrapper
from .catalunya import CatalunyaWrapper
from .valenciana import ValencianaWrapper

_WRAPPERS: dict[str, type[Wrapper]] = {
    "canarias": CanariasWrapper,
    "catalunya": CatalunyaWrapper,
    "valenciana": ValencianaWrapper,
}


def get_wrapper(fuente: str) -> Wrapper | None:
    wrapper_class = _WRAPPERS.get(fuente.lower())
    return wrapper_class() if wrapper_class else None


__all__ = [
    "Wrapper",
    "CanariasWrapper",
    "CatalunyaWrapper",
    "ValencianaWrapper",
    "get_wrapper",
]
