"""Lectores de formato genéricos.

Los extractores no asumen una cabecera ni una codificación concretas: se acepta
BOM, UTF-8 o cp1252, JSON en lista u objeto envoltorio, JSON Lines, XML con o sin
namespace y CSV con delimitador ``,``, ``;``, ``|`` o tabulador.
"""

import csv
import io
import json
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from pathlib import Path
from typing import Any

_ENCODINGS = ("utf-8-sig", "utf-8", "cp1252", "latin-1")
_DELIMITADORES = (",", ";", "|", "\t")
_ENVOLTORIOS = ("data", "items", "results", "registros", "entidades", "rows", "records", "datos")
_XML_SIN_DECLARACION = re.compile(r"^\s*<\?xml[^>]*\?>", re.I)


def read_text(path: Path) -> str:
    """Lee el fichero probando las codificaciones habituales de las AAPP."""

    data = path.read_bytes()
    for encoding in _ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1", errors="replace")


def detect_format(path: Path) -> str:
    """Infiere el formato por extensión y, si no basta, por el contenido."""

    suffix = path.suffix.lower()
    if suffix in {".json", ".jsonl", ".ndjson"}:
        return "json"
    if suffix in {".xml", ".rss", ".atom"}:
        return "xml"
    if suffix in {".csv", ".tsv", ".txt"}:
        return "csv"

    head = read_text(path)[:2048].lstrip("\ufeff \t\r\n")
    if head.startswith("<"):
        return "xml"
    if head.startswith(("{", "[")):
        return "json"
    return "csv"


def read_records(path: Path, record_tags: tuple[str, ...] = ()) -> Iterator[dict[str, Any]]:
    """Devuelve los registros de un fichero sea cual sea su formato."""

    formato = detect_format(path)
    if formato == "json":
        yield from iter_json_records(path)
    elif formato == "xml":
        yield from iter_xml_records(path, record_tags=record_tags)
    else:
        yield from iter_csv_records(path)


def iter_json_records(path: Path) -> Iterator[dict[str, Any]]:
    """Acepta listas, objetos envoltorio y JSON Lines."""

    texto = read_text(path).strip()
    if not texto:
        return
    try:
        payload = json.loads(texto)
    except json.JSONDecodeError:
        for numero, linea in enumerate(texto.splitlines(), start=1):
            linea = linea.strip()
            if not linea:
                continue
            try:
                yield from _filas(json.loads(linea))
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSON inválido en la línea {numero} de {path.name}") from exc
        return
    yield from _filas(payload)


def _filas(payload: Any, profundidad: int = 0) -> Iterator[dict[str, Any]]:
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                yield item
            elif isinstance(item, list):
                yield from _filas(item, profundidad + 1)
        return
    if isinstance(payload, dict):
        for clave in _ENVOLTORIOS:
            if clave in payload:
                yield from _filas(payload[clave], profundidad + 1)
                return
        if profundidad < 2:
            for value in payload.values():
                if isinstance(value, (list, dict)):
                    yield from _filas(value, profundidad + 1)
                    return
        yield payload


def iter_xml_records(
    path: Path, record_tags: tuple[str, ...] = ()
) -> Iterator[dict[str, Any]]:
    """Aplana los registros de un XML ignorando namespaces."""

    root = _parse_xml(path)
    for element in _select_records(root, record_tags):
        row = _flatten(element)
        if row:
            yield row


def _parse_xml(path: Path) -> ET.Element:
    data = path.read_bytes()
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        texto = _XML_SIN_DECLARACION.sub("", read_text(path))
        try:
            return ET.fromstring(texto)
        except ET.ParseError as exc:
            raise ValueError(f"XML inválido en {path.name}: {exc}") from exc


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _select_records(root: ET.Element, record_tags: tuple[str, ...]) -> list[ET.Element]:
    grupos: dict[str, list[ET.Element]] = {}
    for element in root.iter():
        if element is root:
            continue
        grupos.setdefault(_local(element.tag), []).append(element)

    for tag in record_tags:
        candidatos = [
            # Socrata anida <row><row>…</row></row>: el contenedor no es un registro.
            element
            for element in grupos.get(tag.lower(), [])
            if not any(_local(hijo.tag) == tag.lower() for hijo in element.iter() if hijo is not element)
        ]
        if candidatos:
            return candidatos

    # Sin etiqueta conocida: se elige la etiqueta repetida cuyos elementos
    # tengan contenido propio (los campos hoja no son registros).
    repetidos = [
        (len(elementos), _local(elementos[0].tag), elementos)
        for elementos in grupos.values()
        if elementos and len(elementos[0]) > 0
    ]
    if repetidos:
        return max(repetidos, key=lambda item: item[0])[2]

    children = list(root)
    return children or [root]


def _flatten(element: ET.Element) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for key, value in element.attrib.items():
        row.setdefault(_local(key), value)
    for child in element.iter():
        if child is element:
            continue
        texto = (child.text or "").strip()
        if texto:
            row.setdefault(_local(child.tag), texto)
    return row


def iter_csv_records(path: Path) -> Iterator[dict[str, Any]]:
    """Lee CSV/TSV normalizando cabeceras, BOM y delimitador."""

    texto = read_text(path)
    delimiter = _sniff_delimiter(texto)
    reader = csv.DictReader(io.StringIO(texto, newline=""), delimiter=delimiter)
    headers = _normalizar_cabeceras(reader.fieldnames or [])

    for fila in reader:
        row: dict[str, Any] = {}
        for indice, value in enumerate(fila.values()):
            if indice >= len(headers):
                break
            if isinstance(value, str):
                value = value.strip()
            row[headers[indice]] = value
        if any(str(v).strip() for v in row.values() if v is not None):
            yield row


def _normalizar_cabeceras(fieldnames: list[str | None]) -> list[str]:
    headers: list[str] = []
    vistos: dict[str, int] = {}
    for indice, name in enumerate(fieldnames):
        base = (name or f"columna_{indice}").strip()
        clave = base or f"columna_{indice}"
        if clave in vistos:
            vistos[clave] += 1
            clave = f"{clave}_{vistos[clave]}"
        else:
            vistos[clave] = 1
        headers.append(clave)
    return headers


def _sniff_delimiter(texto: str) -> str:
    muestra = "\n".join(texto.splitlines()[:20])
    try:
        return csv.Sniffer().sniff(muestra, delimiters="".join(_DELIMITADORES)).delimiter
    except csv.Error:
        cabecera = muestra.splitlines()[0] if muestra else ""
        conteo = {delim: cabecera.count(delim) for delim in _DELIMITADORES}
        mejor = max(conteo, key=lambda delim: conteo[delim])
        return mejor if conteo[mejor] else ","
