"""Transformación de una fila origen al registro del esquema global.

El módulo no conoce los datasets concretos: resuelve cada atributo a partir de
los alias declarados en :mod:`app.etl.mappings` y aplica normalizaciones
genéricas (CP, provincia, coordenadas, URL, contacto).
"""

import json
import re
from typing import Any

from ..geo.coordinates import utm_to_wgs84
from .keys import normalize_key
from .mappings import (
    AMBITO_ALIASES,
    AMBITO_ALIASES_GLOBALES,
    AMBITOS,
    MAPPINGS,
    PROVINCIAS_CODIGO_NOMBRE,
    UTM_HUSO_POR_FUENTE,
)
from .report import Incidencia

_VALORES_VACIOS = {"_u", "n/a", "null", "nan", "-"}


def _text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, float) and value != value:  # NaN
        return None
    result = str(value).strip()
    return None if not result or result.lower() in _VALORES_VACIOS else result


def _lookup(row: dict[str, Any], alias: str) -> Any:
    """Busca un alias admitiendo abreviaturas tipo ``C.P.`` -> ``cp``."""

    key = normalize_key(alias)
    if key in row:
        return row[key]
    compact = key.replace("_", "")
    for candidate, value in row.items():
        if candidate.replace("_", "") == compact:
            return value
    return None


def _pick(row: dict[str, Any], aliases: list[str]) -> Any:
    for alias in aliases:
        value = _lookup(row, alias)
        if value is not None and str(value).strip() != "":
            return value
    return None


def _digits(value: Any) -> str | None:
    text = _text(value)
    if text is None:
        return None
    digits = re.sub(r"\D", "", text)
    return digits or None


def _parse_float(value: Any) -> float | None:
    text = _text(value)
    if text is None:
        return None
    try:
        return float(text.replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def _parse_int(value: Any) -> int | None:
    number = _parse_float(value)
    return int(number) if number is not None else None


def _clean_contact(values: list[Any]) -> str | None:
    parts: list[str] = []
    for value in values:
        text = _text(value)
        if text and text not in parts:
            parts.append(text)
    return " / ".join(parts) or None


def _address(fuente: str, row: dict[str, Any]) -> str | None:
    """Compone la dirección a partir de los alias presentes.

    Canarias publica la vía en cuatro columnas; el resto de fuentes suele traer
    una sola. En ambos casos se respeta el orden de prioridad del mapping.
    """

    parts: list[str] = []
    for alias in MAPPINGS[fuente]["calle"]:
        text = _text(_lookup(row, alias))
        if text and text not in parts:
            parts.append(text)
    return " ".join(parts) or None


def _ambito(fuente: str, row: dict[str, Any]) -> str:
    source = _text(_pick(row, MAPPINGS[fuente]["ambito"]))
    if not source:
        return "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"
    key = normalize_key(source).replace("_", " ")
    result = AMBITO_ALIASES[fuente].get(key) or AMBITO_ALIASES_GLOBALES.get(key)
    if result:
        return result
    compact = normalize_key(source).upper()
    return compact if compact in AMBITOS else "INCLUSION_SOCIAL"


def _codigo_postal(
    fuente: str, row: dict[str, Any], source_id: str
) -> tuple[str | None, list[Incidencia]]:
    raw = _text(_pick(row, MAPPINGS[fuente]["codigo_postal"]))
    if raw is None:
        return None, [
            Incidencia(
                mensaje="La fuente no proporciona código postal para el esquema global",
                severidad="aviso",
                source_id=source_id,
                campo="codigo_postal",
            )
        ]
    digits = _digits(raw)
    if digits is None:
        return raw, [
            Incidencia(
                mensaje=f"Código postal no numérico: {raw}",
                severidad="aviso",
                source_id=source_id,
                campo="codigo_postal",
            )
        ]
    normalizado = digits.zfill(5) if len(digits) < 5 else digits[:5]
    if normalizado != raw:
        return normalizado, [
            Incidencia(
                mensaje=f"Código postal reparado: {raw} -> {normalizado}",
                severidad="reparado",
                source_id=source_id,
                campo="codigo_postal",
            )
        ]
    return normalizado, []


def _provincia(
    fuente: str, row: dict[str, Any], cp: str | None, localidad_codigo: str | None
) -> tuple[str | None, str | None]:
    """Obtiene la provincia del origen o la deriva del CP / código municipal."""

    mapping = MAPPINGS[fuente]
    codigo = _digits(_pick(row, mapping["provincia_codigo"]))
    nombre = _text(_pick(row, mapping["provincia_nombre"]))
    if codigo:
        codigo = codigo.zfill(2)[:2]
    if codigo is None:
        for candidato in (localidad_codigo, cp):
            digits = _digits(candidato)
            if digits and len(digits) >= 2 and digits[:2] in PROVINCIAS_CODIGO_NOMBRE:
                codigo = digits[:2]
                break
    if codigo and not nombre:
        nombre = PROVINCIAS_CODIGO_NOMBRE.get(codigo)
    if codigo is None and nombre:
        buscado = normalize_key(nombre)
        for code, name in PROVINCIAS_CODIGO_NOMBRE.items():
            if normalize_key(name) == buscado:
                codigo = code
                break
    return codigo, nombre


def _coordenadas(
    fuente: str, row: dict[str, Any]
) -> tuple[float | None, float | None, bool]:
    """Devuelve ``(longitud, latitud, convertida_desde_utm)``."""

    mapping = MAPPINGS[fuente]
    lat = _parse_float(_pick(row, mapping["latitud"]))
    lon = _parse_float(_pick(row, mapping["longitud"]))
    if _validas(lat, lon):
        return lon, lat, False

    x = _parse_float(_pick(row, mapping["utm_x"]))
    y = _parse_float(_pick(row, mapping["utm_y"]))
    if x is None or y is None:
        wkt = _text(_lookup(row, "wkt")) or ""
        match = re.search(r"POINT\s*\(\s*(-?[\d.]+)\s+(-?[\d.]+)", wkt, re.I)
        if match:
            x, y = float(match.group(1)), float(match.group(2))
    if x is None or y is None:
        return None, None, False

    # Algunos orígenes publican x/y en grados decimales en lugar de UTM.
    if _validas(y, x):
        return x, y, False

    huso = _parse_int(_pick(row, mapping["utm_huso"])) or UTM_HUSO_POR_FUENTE.get(fuente, 30)
    lat, lon = utm_to_wgs84(x, y, huso)
    if _validas(lat, lon):
        return lon, lat, True
    return None, None, False


def _validas(lat: float | None, lon: float | None) -> bool:
    if lat is None or lon is None:
        return False
    if lat == 0 and lon == 0:
        return False
    return -90 <= lat <= 90 and -180 <= lon <= 180


def build_entidad(
    fuente: str, row: dict[str, Any], index: int
) -> tuple[dict[str, Any] | None, list[Incidencia]]:
    """Convierte una fila de origen en el diccionario del esquema global."""

    if fuente not in MAPPINGS:
        raise ValueError(f"Fuente no soportada: {fuente}")

    normalized = {normalize_key(k): v for k, v in row.items() if k is not None}
    mapping = MAPPINGS[fuente]
    incidencias: list[Incidencia] = []

    source_id = _text(_pick(normalized, mapping["source_id"])) or f"{fuente}-{index}"
    nombre = _text(_pick(normalized, mapping["nombre"]))
    if not nombre:
        incidencias.append(
            Incidencia(
                mensaje="Registro sin nombre: se descarta",
                severidad="error",
                source_id=source_id,
                campo="nombre",
            )
        )
        return None, incidencias

    cod_entidad = _text(_pick(normalized, mapping["cod_entidad"]))
    localidad_codigo = _text(_pick(normalized, mapping["localidad_codigo"]))
    localidad_nombre = _text(_pick(normalized, mapping["localidad_nombre"]))
    cp, cp_incidencias = _codigo_postal(fuente, normalized, source_id)
    incidencias.extend(cp_incidencias)
    provincia_codigo, provincia_nombre = _provincia(fuente, normalized, cp, localidad_codigo)

    longitud, latitud, convertida = _coordenadas(fuente, normalized)
    if convertida:
        incidencias.append(
            Incidencia(
                mensaje="Coordenadas UTM convertidas a WGS84",
                severidad="reparado",
                source_id=source_id,
                campo="coordenadas",
            )
        )

    url = _text(_pick(normalized, mapping["url"]))
    if url and not url.startswith(("http://", "https://")):
        url = "https://" + url

    contacto = _clean_contact(
        [_lookup(normalized, alias) for alias in mapping["contacto"]]
    )

    return {
        "fuente": fuente,
        "source_id": source_id,
        "cod_entidad": cod_entidad,
        "nombre": nombre,
        "ambito": _ambito(fuente, normalized),
        "direccion": _address(fuente, normalized),
        "codigo_postal": cp,
        "longitud": longitud,
        "latitud": latitud,
        "descripcion": _text(_pick(normalized, mapping["descripcion"])),
        "contacto": contacto,
        "url": url,
        "localidad_codigo": localidad_codigo,
        "localidad_nombre": localidad_nombre,
        "provincia_codigo": provincia_codigo,
        "provincia_nombre": provincia_nombre,
        "datos_origen": json.dumps(row, ensure_ascii=False, default=str),
    }, incidencias
