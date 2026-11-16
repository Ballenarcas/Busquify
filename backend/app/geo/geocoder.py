"""Geocodificación con Nominatim (OpenStreetMap) y caché persistente en disco.

- Política de uso de Nominatim: máximo 1 petición por segundo y User-Agent identificativo.
  Por eso cada consulta se guarda en data/cache/geocode.json: la segunda carga del mismo
  fichero no hace ninguna petición, y la caché se versiona para que la demo sea instantánea.
- Se cachean también las respuestas vacías, para no repetir consultas que ya fallaron.
"""

import json
import math
import re
import threading
import unicodedata
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx

from ..config import get_settings

USER_AGENT = "Busquify-IEI/1.0 (practica universitaria de Integracion e Interoperabilidad)"
INTERVALO = 1.1  # segundos entre peticiones
# Una calle encontrada con otro nombre de "ciudad" se acepta si está a menos de esto del centro del
# municipio: Nominatim etiqueta muchas calles con el barrio o la entidad de población
# ('La Cuesta' en vez de 'San Cristóbal de La Laguna'), no con el municipio.
DISTANCIA_MAX_KM = 3.0


@dataclass
class Resultado:
    latitud: float
    longitud: float
    codigo_postal: str | None
    precision: str  # "direccion" | "municipio"
    nota: str | None = None  # aviso para el informe (p. ej. calle aceptada por cercanía)


class Geocodificador:
    def __init__(self, cache_path: Path, base_url: str, activo: bool) -> None:
        self.cache_path = cache_path
        self.base_url = base_url.rstrip("/")
        self.activo = activo
        self._lock = threading.Lock()
        self._ultima = 0.0
        self._cache: dict[str, Any] = {}
        self._pendientes = 0
        if cache_path.is_file():
            self._cache = json.loads(cache_path.read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ API
    def buscar(self, calle: str | None, municipio: str | None, cp: str | None,
               provincia: str | None, provincia_codigo: str | None) -> Resultado | None:
        """Busca primero la dirección completa y, si falla, el municipio (resultado aproximado).

        Se descarta cualquier resultado cuyo CP no sea de la provincia esperada: evita colocar
        una calle homónima de otra provincia.
        """
        intentos = []
        if calle and (municipio or cp):
            # Búsqueda estructurada: calle + municipio + CP.
            intentos.append(("direccion", {"street": calle, "city": municipio, "postalcode": cp, "country": "España"}))
        if municipio:
            # Búsqueda libre del municipio con su provincia (desambigua municipios homónimos).
            intentos.append(("municipio", {"q": ", ".join(p for p in (municipio, provincia, "España") if p)}))
        elif cp:
            intentos.append(("municipio", {"postalcode": cp, "country": "España"}))

        candidata = None  # calle encontrada con otra "ciudad": se decide al conocer el centro del municipio
        for precision, params in intentos:
            params = {k: v for k, v in params.items() if v}
            datos = self._consultar("search", {**params, "format": "jsonv2", "addressdetails": 1,
                                               "limit": 1, "countrycodes": "es"})
            if not datos:
                continue
            lugar = datos[0]
            cp_lugar = (lugar.get("address") or {}).get("postcode")
            cp_lugar = cp_lugar if cp_lugar and len(cp_lugar) == 5 and cp_lugar.isdigit() else None
            if provincia_codigo and cp_lugar and cp_lugar[:2] != provincia_codigo:
                continue
            # Una calle encontrada en OTRO municipio es un falso positivo (calle homónima).
            ciudad = (lugar.get("address") or {}).get("city")
            if precision == "direccion" and municipio and ciudad and not _mismo_municipio(municipio, ciudad):
                candidata = (lugar, cp_lugar, ciudad)
                continue
            if precision == "municipio" and candidata:
                c_lugar, c_cp, c_ciudad = candidata
                km = _distancia_km(float(c_lugar["lat"]), float(c_lugar["lon"]), float(lugar["lat"]), float(lugar["lon"]))
                if km <= DISTANCIA_MAX_KM:
                    return Resultado(float(c_lugar["lat"]), float(c_lugar["lon"]), c_cp, "direccion",
                                     nota=f"Calle encontrada en '{c_ciudad}', a {km:.1f} km del centro de "
                                          f"'{municipio}': se acepta como dirección del municipio")
            return Resultado(float(lugar["lat"]), float(lugar["lon"]), cp_lugar, precision)
        return None

    def codigo_postal_inverso(self, latitud: float, longitud: float) -> str | None:
        """CP del punto (geocodificación inversa)."""
        datos = self._consultar("reverse", {"lat": f"{latitud:.6f}", "lon": f"{longitud:.6f}",
                                            "format": "jsonv2", "zoom": 18, "addressdetails": 1})
        cp = ((datos or {}).get("address") or {}).get("postcode") if isinstance(datos, dict) else None
        return cp if cp and len(cp) == 5 and cp.isdigit() else None

    # ------------------------------------------------------------ interno
    def _consultar(self, endpoint: str, params: dict[str, Any]) -> Any:
        clave = endpoint + "?" + "&".join(f"{k}={params[k]}" for k in sorted(params))
        if clave in self._cache:
            return self._cache[clave]
        if not self.activo:
            return None
        with self._lock:
            espera = INTERVALO - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            self._ultima = time.monotonic()
            try:
                respuesta = httpx.get(f"{self.base_url}/{endpoint}", params=params,
                                      headers={"User-Agent": USER_AGENT, "Accept-Language": "es"},
                                      timeout=15.0)
                respuesta.raise_for_status()
                datos = _recortar(respuesta.json())
            except (httpx.HTTPError, ValueError):
                return None  # Error de red: no se cachea, se reintentará en la próxima carga.
            self._cache[clave] = datos
            self._pendientes += 1
            if self._pendientes >= 25:
                self.guardar()
            return datos

    def guardar(self) -> None:
        """Escribe la caché a disco (cada 25 consultas nuevas y al terminar cada carga)."""
        if not self._pendientes:
            return
        self._pendientes = 0
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._cache, ensure_ascii=False, indent=0), encoding="utf-8")
        tmp.replace(self.cache_path)


def _clave(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto)
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if not unicodedata.combining(c)).lower())


def _mismo_municipio(esperado: str, obtenido: str) -> bool:
    """Comparación tolerante: 'La Laguna' ~ 'San Cristóbal de La Laguna', 'Alacant/Alicante' ~ 'Alicante'."""
    obtenido_k = _clave(obtenido)
    return any(_clave(p) and (_clave(p) in obtenido_k or obtenido_k in _clave(p)) for p in esperado.split("/"))


def _distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia en km entre dos puntos (fórmula del haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


def _recortar(datos: Any) -> Any:
    """Guarda en la caché solo lo que se usa: coordenadas y CP."""
    def uno(lugar: dict[str, Any]) -> dict[str, Any]:
        direccion = lugar.get("address") or {}
        ciudad = next((direccion[k] for k in ("city", "town", "village", "municipality") if direccion.get(k)), None)
        return {"lat": lugar.get("lat"), "lon": lugar.get("lon"),
                "address": {"postcode": direccion.get("postcode"), "city": ciudad}}
    if isinstance(datos, list):
        return [uno(lugar) for lugar in datos[:1]]
    if isinstance(datos, dict) and "error" not in datos:
        return uno(datos)
    return None


@lru_cache
def get_geocodificador() -> Geocodificador:
    s = get_settings()
    return Geocodificador(s.geocache_path, s.nominatim_url, s.geocodificacion_activa)
