"""Transformación de una fila origen al registro del esquema global.

El módulo no conoce los datasets concretos: resuelve cada atributo a partir de
los alias declarados en :mod:`app.etl.mappings` y aplica normalizaciones
genéricas (CP, provincia, coordenadas, URL, contacto).
"""

import hashlib
import json
import re
from collections.abc import Callable
from typing import Any

import httpx

from ..geo.coordinates import geocodificar as geocodificar_direccion
from ..geo.coordinates import utm_to_wgs84
from .keys import normalize_key
from .mappings import (
    AMBITO_ALIASES,
    AMBITO_ALIASES_GLOBALES,
    AMBITOS,
    MAPPINGS,
    PROVINCIAS_CODIGO_NOMBRE,
    UTM_HUSO_POR_FUENTE,
    campo_propio,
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


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I)


def _contacto(values: list[Any], source_id: str) -> tuple[str | None, list[Incidencia]]:
    """Teléfonos (9 dígitos, admite +34 / (34)) y emails válidos; el resto se avisa y no se guarda."""

    partes: list[str] = []
    incidencias: list[Incidencia] = []
    for value in values:
        for trozo in re.split(r"[\n/;|]+", _text(value) or ""):
            trozo = trozo.strip()
            if not trozo:
                continue
            if "@" in trozo:
                valido = trozo if _EMAIL.match(trozo) else None
                tipo = "Email"
            else:
                digits = re.sub(r"\D", "", trozo)
                if len(digits) == 11 and digits.startswith("34"):
                    digits = digits[2:]
                valido = digits if len(digits) == 9 and digits[0] in "6789" else None
                tipo = "Teléfono"
            if valido is None:
                incidencias.append(
                    Incidencia(
                        mensaje=f"{tipo} con formato inválido '{trozo}': no se guarda",
                        severidad="aviso", source_id=source_id, campo="contacto",
                    )
                )
            elif valido not in partes:
                partes.append(valido)
    return " / ".join(partes) or None, incidencias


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


AMBITO_POR_DEFECTO = "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"
AMBITO_DESCONOCIDO = "INCLUSION_SOCIAL"


def _ambito(fuente: str, row: dict[str, Any], source_id: str) -> tuple[str, list[Incidencia]]:
    source = _text(_pick(row, MAPPINGS[fuente]["ambito"]))
    if not source:
        # Si la fuente nunca publica ámbito (Catalunya) el pipeline lo avisa una vez por carga.
        if not campo_propio(fuente, "ambito"):
            return AMBITO_POR_DEFECTO, []
        return AMBITO_POR_DEFECTO, [
            Incidencia(
                mensaje=f"Ámbito vacío en origen: se asigna {AMBITO_POR_DEFECTO}",
                severidad="reparado", source_id=source_id, campo="ambito",
            )
        ]
    key = normalize_key(source).replace("_", " ")
    result = AMBITO_ALIASES[fuente].get(key) or AMBITO_ALIASES_GLOBALES.get(key)
    if result:
        return result, []
    compact = normalize_key(source).upper()
    if compact in AMBITOS:
        return compact, []
    return AMBITO_DESCONOCIDO, [
        Incidencia(
            mensaje=f"Ámbito desconocido '{source}': se asigna {AMBITO_DESCONOCIDO}",
            severidad="reparado", source_id=source_id, campo="ambito",
        )
    ]


def _codigo_postal(
    fuente: str, row: dict[str, Any], source_id: str
) -> tuple[str | None, list[Incidencia]]:
    raw = _text(_pick(row, MAPPINGS[fuente]["codigo_postal"]))
    if raw is None:
        if not campo_propio(fuente, "codigo_postal"):
            return None, []  # la fuente no lo publica: el pipeline avisa una vez por carga
        return None, [
            Incidencia(
                mensaje="Registro sin código postal",
                severidad="aviso",
                source_id=source_id,
                campo="codigo_postal",
            )
        ]
    digits = _digits(raw)
    if digits is None:
        return None, [
            Incidencia(
                mensaje=f"Código postal no numérico: {raw}: se anula",
                severidad="aviso",
                source_id=source_id,
                campo="codigo_postal",
            )
        ]
    normalizado = digits.zfill(5) if len(digits) < 5 else digits[:5]
    if normalizado[:2] not in PROVINCIAS_CODIGO_NOMBRE:
        return None, [
            Incidencia(
                mensaje=f"Código postal fuera de rango (provincia {normalizado[:2]}): {raw}: se anula",
                severidad="aviso",
                source_id=source_id,
                campo="codigo_postal",
            )
        ]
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


def _codigo_provincia_por_nombre(nombre: str | None) -> str | None:
    # Admite nombres bilingües de la fuente: "València/Valencia", "Castelló/Castellón".
    for parte in (nombre or "").split("/"):
        buscado = normalize_key(parte)
        for code, name in PROVINCIAS_CODIGO_NOMBRE.items():
            if buscado and normalize_key(name) == buscado:
                return code
    return None


def _prefijo_provincia(codigo: str | None) -> str | None:
    """Provincia de un CP o código INE municipal de 5 dígitos."""

    digits = _digits(codigo)
    if digits and len(digits) == 5 and digits[:2] in PROVINCIAS_CODIGO_NOMBRE:
        return digits[:2]
    return None


def _provincia(
    fuente: str, row: dict[str, Any], cp: str | None, municipio_codigo: str | None, source_id: str
) -> tuple[str | None, str | None, list[Incidencia]]:
    """Provincia del origen o, si falta o no existe, derivada del CP reparado / código INE.

    Si el origen trae provincia y el CP o el municipio apuntan a otra, se avisa
    (error semántico): no se sabe cuál de los dos datos es el correcto.
    """

    mapping = MAPPINGS[fuente]
    incidencias: list[Incidencia] = []
    origen = _text(_pick(row, mapping["provincia_codigo"]))
    nombre_origen = _text(_pick(row, mapping["provincia_nombre"]))
    digits = _digits(origen)
    codigo = digits.zfill(2) if digits and len(digits) <= 2 else None
    if codigo not in PROVINCIAS_CODIGO_NOMBRE:
        codigo = _codigo_provincia_por_nombre(nombre_origen)

    derivadas = {
        "código postal": (cp, _prefijo_provincia(cp)),
        "código de municipio": (municipio_codigo, _prefijo_provincia(municipio_codigo)),
    }
    if codigo is None:
        codigo = next((prov for _, prov in derivadas.values() if prov), None)
        propia = campo_propio(fuente, "provincia_codigo") or campo_propio(fuente, "provincia_nombre")
        if codigo and propia:
            incidencias.append(
                Incidencia(
                    mensaje=f"Provincia '{origen or nombre_origen or ''}' vacía o inexistente: "
                    f"se deriva {codigo}",
                    severidad="reparado", source_id=source_id, campo="provincia",
                )
            )
    else:
        for etiqueta, (valor, prov) in derivadas.items():
            if prov and prov != codigo:
                incidencias.append(
                    Incidencia(
                        mensaje=f"El {etiqueta} {valor} no corresponde a la provincia {codigo}",
                        severidad="aviso", source_id=source_id, campo="provincia",
                    )
                )
    nombre = PROVINCIAS_CODIGO_NOMBRE.get(codigo) if codigo else None
    return codigo, nombre, incidencias


def _aviso_conversor(exc: Exception, source_id: str) -> Incidencia:
    return Incidencia(
        mensaje=f"Conversor de coordenadas no disponible ({type(exc).__name__}): coordenadas nulas",
        severidad="aviso", source_id=source_id, campo="coordenadas",
    )


# Cajas aproximadas (lat_min, lat_max, lon_min, lon_max) de la comunidad de cada fuente.
CAJAS_COMUNIDAD: dict[str, tuple[float, float, float, float]] = {
    "canarias": (27.4, 29.5, -18.4, -13.3),
    "catalunya": (40.5, 42.9, 0.1, 3.4),
    "valenciana": (37.8, 40.8, -1.6, 0.7),
}


def en_comunidad(fuente: str, lat: float | None, lon: float | None) -> bool:
    if not _validas(lat, lon):
        return False
    caja = CAJAS_COMUNIDAD.get(fuente)
    return caja is None or (caja[0] <= lat <= caja[1] and caja[2] <= lon <= caja[3])


def _ubicar(
    fuente: str,
    convertir: Callable[[float, float], tuple[float, float] | None],
    a: float,
    b: float,
    source_id: str,
    mensaje: str | None,
) -> tuple[float | None, float | None, list[Incidencia]]:
    """Prueba (a, b) y, si cae fuera de la comunidad, (b, a): coordenadas intercambiadas."""

    for intercambiadas, (p, q) in enumerate(((a, b), (b, a))):
        punto = convertir(p, q)
        if punto and en_comunidad(fuente, *punto):
            textos = [mensaje]
            if intercambiadas:
                textos.append("Coordenadas intercambiadas en origen: se corrigen")
            return punto[1], punto[0], [
                Incidencia(mensaje=t, severidad="reparado", source_id=source_id, campo="coordenadas")
                for t in textos
                if t
            ]
    return None, None, [
        Incidencia(
            mensaje=f"Coordenadas ({a}, {b}) fuera de la comunidad de la fuente: se descarta",
            severidad="error", source_id=source_id, campo="coordenadas",
        )
    ]


def _coordenadas(
    fuente: str, row: dict[str, Any], source_id: str
) -> tuple[float | None, float | None, list[Incidencia]]:
    """Devuelve ``(longitud, latitud, incidencias)``; UTM se convierte vía el conversor HTTP."""

    mapping = MAPPINGS[fuente]
    lat = _parse_float(_pick(row, mapping["latitud"]))
    lon = _parse_float(_pick(row, mapping["longitud"]))
    if lat is not None and lon is not None:
        return _ubicar(fuente, lambda p, q: (p, q), lat, lon, source_id, None)

    x = _parse_float(_pick(row, mapping["utm_x"]))
    y = _parse_float(_pick(row, mapping["utm_y"]))
    if x is None or y is None:
        wkt = _text(_lookup(row, "wkt")) or ""
        match = re.search(r"POINT\s*\(\s*(-?[\d.]+)\s+(-?[\d.]+)", wkt, re.I)
        if match:
            x, y = float(match.group(1)), float(match.group(2))
    if x is None or y is None:
        return None, None, []

    # Algunos orígenes publican x/y en grados decimales en lugar de UTM.
    if _validas(y, x) or _validas(x, y):
        return _ubicar(fuente, lambda p, q: (p, q), y, x, source_id, None)

    huso = _parse_int(_pick(row, mapping["utm_huso"])) or UTM_HUSO_POR_FUENTE.get(fuente, 30)
    try:
        return _ubicar(
            fuente, lambda p, q: utm_to_wgs84(p, q, huso), x, y, source_id,
            "Coordenadas UTM convertidas a WGS84",
        )
    except httpx.HTTPError as exc:
        return None, None, [_aviso_conversor(exc, source_id)]


def geocodificar_entidad(entidad: dict[str, Any]) -> list[Incidencia]:
    """Rellena latitud/longitud de una entidad sin coordenadas a partir de su dirección."""

    partes = ("direccion", "codigo_postal", "localidad_nombre", "provincia_nombre")
    longitud, latitud, incidencias = _geocodificar(
        entidad["fuente"], tuple(entidad.get(campo) for campo in partes), entidad["source_id"]
    )
    entidad["longitud"], entidad["latitud"] = longitud, latitud
    return incidencias


def _geocodificar(
    fuente: str, partes: tuple[str | None, ...], source_id: str
) -> tuple[float | None, float | None, list[Incidencia]]:
    consulta = ", ".join(parte for parte in (*partes, "España") if parte)
    try:
        resultado = geocodificar_direccion(consulta)
    except httpx.HTTPError as exc:
        return None, None, [_aviso_conversor(exc, source_id)]
    if resultado is None:
        return None, None, [
            Incidencia(
                mensaje=f"Dirección no encontrada al geocodificar: {consulta}",
                severidad="aviso", source_id=source_id, campo="coordenadas",
            )
        ]
    lat, lon = resultado
    if not en_comunidad(fuente, lat, lon):
        # Aviso y no error: los registros incluyen entidades con sede en otra comunidad.
        return None, None, [
            Incidencia(
                mensaje=f"La geocodificación de '{consulta}' cae fuera de la comunidad: se ignora",
                severidad="aviso", source_id=source_id, campo="coordenadas",
            )
        ]
    return lon, lat, [
        Incidencia(
            mensaje="Coordenadas obtenidas geocodificando la dirección",
            severidad="reparado", source_id=source_id, campo="coordenadas",
        )
    ]


def _validas(lat: float | None, lon: float | None) -> bool:
    if lat is None or lon is None:
        return False
    if lat == 0 and lon == 0:
        return False
    return -90 <= lat <= 90 and -180 <= lon <= 180


def clave_duplicado(nombre: str | None, direccion: str | None) -> str:
    """Nombre + dirección normalizados: dos filas con la misma clave son probables duplicados."""

    return f"{normalize_key(nombre or '')}|{normalize_key(direccion or '')}"


def _codigo_localidad(
    municipio_codigo: str | None, provincia_codigo: str | None, nombre: str | None
) -> str | None:
    """Clave estable por municipio: código INE si existe; si no, provincia + nombre.

    No se usa el CP (varios CP por municipio partirían una localidad en varias).
    """

    digits = _digits(municipio_codigo)
    if digits and len(digits) == 5:
        return digits
    if provincia_codigo and nombre:
        return f"{provincia_codigo}-{normalize_key(nombre)}"
    return None


def _hash_estable(nombre: str | None, direccion: str | None, localidad: str | None) -> str:
    """Último recurso como source_id: no depende de la posición de la fila."""

    clave = "|".join(normalize_key(parte or "") for parte in (nombre, direccion, localidad))
    return "h-" + hashlib.sha1(clave.encode("utf-8")).hexdigest()[:16]


def build_entidad(
    fuente: str, row: dict[str, Any], index: int
) -> tuple[dict[str, Any] | None, list[Incidencia]]:
    """Convierte una fila de origen en el diccionario del esquema global."""

    if fuente not in MAPPINGS:
        raise ValueError(f"Fuente no soportada: {fuente}")

    normalized = {normalize_key(k): v for k, v in row.items() if k is not None}
    mapping = MAPPINGS[fuente]
    incidencias: list[Incidencia] = []

    nombre = _text(_pick(normalized, mapping["nombre"]))
    direccion = _address(fuente, normalized)
    localidad_nombre = _text(_pick(normalized, mapping["localidad_nombre"]))
    source_id = _text(_pick(normalized, mapping["source_id"])) or _hash_estable(
        nombre, direccion, localidad_nombre
    )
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
    municipio_codigo = _text(_pick(normalized, mapping["localidad_codigo"]))
    cp, cp_incidencias = _codigo_postal(fuente, normalized, source_id)
    incidencias.extend(cp_incidencias)
    provincia_codigo, provincia_nombre, prov_incidencias = _provincia(
        fuente, normalized, cp, municipio_codigo, source_id
    )
    incidencias.extend(prov_incidencias)
    localidad_codigo = _codigo_localidad(municipio_codigo, provincia_codigo, localidad_nombre)
    ambito, ambito_incidencias = _ambito(fuente, normalized, source_id)
    incidencias.extend(ambito_incidencias)

    longitud, latitud, coord_incidencias = _coordenadas(fuente, normalized, source_id)
    incidencias.extend(coord_incidencias)

    url = _text(_pick(normalized, mapping["url"]))
    if url and not url.startswith(("http://", "https://")):
        url = "https://" + url

    contacto, contacto_incidencias = _contacto(
        [_lookup(normalized, alias) for alias in mapping["contacto"]], source_id
    )
    incidencias.extend(contacto_incidencias)

    return {
        "fuente": fuente,
        "source_id": source_id,
        "cod_entidad": cod_entidad,
        "nombre": nombre,
        "ambito": ambito,
        "direccion": direccion,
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
