"""Normalización de nombres de campo.

Los datasets de origen no son homogéneos: unos traen ``código_postal`` y otros
``codigo_postal``, ``Codi_Postal`` o ``n_mero_registre`` (caracteres acentuados
sustituidos por guiones bajos por el exportador). Todas las comparaciones de
cabeceras pasan por :func:`normalize_key` para que los mappings sean genéricos.
"""

import re
import unicodedata
from typing import Any


def normalize_key(value: Any) -> str:
    """Devuelve la clave canónica de un nombre de campo.

    Elimina acentos, pasa a minúsculas y sustituye cualquier secuencia de
    caracteres no alfanuméricos por un único guion bajo::

        >>> normalize_key("Código Postal")
        'codigo_postal'
        >>> normalize_key("adreça")
        'adreca'
    """

    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
