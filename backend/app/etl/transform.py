import json
import re
import unicodedata
from typing import Any

from ..geo.coordinates import utm_to_wgs84
from .mappings import AMBITO_ALIASES, AMBITOS, MAPPINGS, PROVINCIAS_CODIGO_NOMBRE
from .report import Incidencia


def _key(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _text(value: Any) -> str | None:
    if value is None:
        return None
    result = str(value).strip()
    return None if not result or result.upper() in {"_U", "N/A", "NULL", "NAN"} else result


def _pick(row: dict[str, Any], aliases: list[str]) -> Any:
    for alias in aliases:
        val = row.get(_key(alias))
        if val is not None and str(val).strip() != "":
            return val
    return None


def _parse_float(value: Any) -> float | None:
    value = _text(value)
    if value is None:
        return None
    try:
        return float(value.replace(" ", "").replace(",", "."))
    except ValueError:
        return None


def _clean_contact(values: list[Any]) -> str | None:
    parts = []
    for value in values:
        value = _text(value)
        if value and value not in parts:
            parts.append(value)
    return " / ".join(parts) or None


def _address(fuente: str, row: dict[str, Any]) -> str | None:
    if fuente == "canarias":
        parts = [_text(row.get(_key(k))) for k in (
            "direccion_tipo_via", "direccion_nombre_via", "direccion_numero", "direccion_complemento")]
        return " ".join(p for p in parts if p)
    return _text(_pick(row, MAPPINGS[fuente]["calle"]))


def _ambito(fuente: str, row: dict[str, Any]) -> str:
    if fuente == "catalunya":
        return "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"
    source = _text(_pick(row, MAPPINGS[fuente]["ambito"]))
    if not source:
        return "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"
    value = _key(source).replace("_", " ")
    result = AMBITO_ALIASES[fuente].get(value)
    if result:
        return result
    # Normalize source categories that already match the global enumeration.
    compact = _key(source).upper()
    return compact if compact in AMBITOS else "INCLUSION_SOCIAL"


def _coordinates(fuente: str, row: dict[str, Any]) -> tuple[float | None, float | None]:
    mapping = MAPPINGS[fuente]
    lat = _parse_float(_pick(row, mapping["latitud"]))
    lon = _parse_float(_pick(row, mapping["longitud"]))
    if lat is not None and lon is not None and -90 <= lat <= 90 and -180 <= lon <= 180:
        return lon, lat
    if fuente == "valenciana":
        x = _parse_float(_pick(row, ["x_25830"]))
        y = _parse_float(_pick(row, ["y_25830"]))
        if x is None or y is None:
            wkt = _text(row.get("wkt")) or ""
            match = re.search(r"POINT\s*\(\s*([\d.]+)\s+([\d.]+)", wkt, re.I)
            if match:
                x, y = float(match.group(1)), float(match.group(2))
        if x is not None and y is not None:
            lat, lon = utm_to_wgs84(x, y, 30)
            return lon, lat
    return None, None


def build_entidad(fuente: str, row: dict[str, Any], index: int) -> tuple[dict[str, Any] | None, list[Incidencia]]:
    normalized = {_key(k): v for k, v in row.items() if k is not None}
    mapping = MAPPINGS[fuente]
    incidencias: list[Incidencia] = []
    source_id = _text(_pick(normalized, mapping["source_id"])) or f"{fuente}-{index}"
    nombre = _text(_pick(normalized, mapping["nombre"]))
    cod_entidad = _text(_pick(normalized, mapping["cod_entidad"]))
    if not nombre:
        incidencias.append(Incidencia(mensaje="Registro sin nombre: se descarta", severidad="error", source_id=source_id, campo="nombre"))
        return None, incidencias

    localidad_codigo = _text(_pick(normalized, mapping["localidad_codigo"]))
    localidad_nombre = _text(_pick(normalized, mapping["localidad_nombre"]))
    provincia_codigo = _text(_pick(normalized, mapping["provincia_codigo"]))
    provincia_nombre = _text(_pick(normalized, mapping["provincia_nombre"]))
    if fuente == "catalunya":
        provincia_codigo = (localidad_codigo or "")[:2] or None
        provincia_nombre = PROVINCIAS_CODIGO_NOMBRE.get(provincia_codigo or "")
    elif fuente == "canarias":
        # The source municipality id is an INE code; province id is retained as provided.
        pass
    elif fuente == "valenciana":
        provincia_codigo = (localidad_codigo or "")[:2] or None
        provincia_nombre = {
            "03": "Alacant", "12": "Castelló", "46": "València"
        }.get(provincia_codigo, provincia_nombre)

    cp = _text(_pick(normalized, mapping["codigo_postal"]))
    if fuente == "catalunya" and cp:
        cp = re.sub(r"\D", "", cp).zfill(5)[-5:]
    elif not cp and fuente in {"canarias", "valenciana"}:
        incidencias.append(Incidencia(mensaje="La fuente no proporciona código postal para el esquema global", severidad="aviso", source_id=source_id, campo="codigo_postal"))

    longitud, latitud = _coordinates(fuente, normalized)
    if longitud is not None and fuente == "valenciana":
        incidencias.append(Incidencia(mensaje="Coordenadas UTM convertidas a WGS84", severidad="reparado", source_id=source_id, campo="coordenadas"))
    url = _text(_pick(normalized, mapping["url"]))
    if url and fuente == "canarias" and not url.startswith(("http://", "https://")):
        url = "https://" + url

    contacto_aliases = mapping["contacto"]
    contacto = _clean_contact([normalized.get(_key(a)) for a in contacto_aliases])
    provincia_nombre = provincia_nombre or PROVINCIAS_CODIGO_NOMBRE.get((provincia_codigo or "")[:2])
    address = _address(fuente, normalized)
    ambito = _ambito(fuente, normalized)
    # Keep the global UML attributes and source traceability in one row.
    return {
        "fuente": fuente, "source_id": source_id, "cod_entidad": cod_entidad, "nombre": nombre,
        "ambito": ambito, "direccion": address,
        "codigo_postal": cp, "longitud": longitud, "latitud": latitud,
        "descripcion": None, "contacto": contacto, "url": url,
        "localidad_codigo": localidad_codigo, "localidad_nombre": localidad_nombre,
        "provincia_codigo": provincia_codigo, "provincia_nombre": provincia_nombre,
        "datos_origen": json.dumps(row, ensure_ascii=False, default=str),
    }, incidencias
