"""Geocodificación con Selenium sobre coordenadas-gps.com (ver navegador.py) y caché en disco.

- Entre búsqueda y búsqueda se hace una pausa (GEOCODIFICACION_PAUSA) para no saturar la web.
  Por eso cada consulta se guarda en data/cache/geocode.json: la segunda carga del mismo
  fichero no abre el navegador, y la caché se versiona para que la demo sea instantánea.
- Se cachean también las respuestas vacías, para no repetir consultas que ya fallaron.
- Aquí está la validación de los resultados (provincia, calle homónima de otro municipio...).
"""

import json
import math
import re
import threading
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from ...config import get_settings
from .navegador import NavegadorGPS

# Una calle encontrada con otro nombre de "ciudad" se acepta si está a menos de esto del centro del
# municipio: la web etiqueta muchas calles con el barrio o la entidad de población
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
    def __init__(self, cache_path: Path, navegador: NavegadorGPS | None, activo: bool) -> None:
        self.cache_path = cache_path
        self.navegador = navegador
        self.activo = activo and navegador is not None
        self._lock = threading.Lock()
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
        def unir(*partes: str | None) -> str:
            return ", ".join(p for p in partes if p)

        intentos = []
        if calle and (municipio or cp):
            # Calle + CP y municipio + provincia.
            intentos.append(("direccion", unir(calle, " ".join(p for p in (cp, municipio) if p), provincia, "España")))
        if municipio:
            # Solo el municipio con su provincia (desambigua municipios homónimos).
            intentos.append(("municipio", unir(municipio, provincia, "España")))
        elif cp:
            intentos.append(("municipio", unir(cp, "España")))

        candidata = None  # calle encontrada con otra "ciudad": se decide al conocer el centro del municipio
        for precision, consulta in intentos:
            datos = self._consultar("buscar", consulta)
            if not datos:
                continue
            lugar = datos[0]
            cp_lugar = (lugar.get("address") or {}).get("postcode")
            cp_lugar = cp_lugar if cp_lugar and len(cp_lugar) == 5 and cp_lugar.isdigit() else None
            if provincia_codigo and cp_lugar and cp_lugar[:2] != provincia_codigo:
                continue
            # Si la web no encuentra la calle devuelve el municipio sin CP ("Breña Alta, Canarias, España").
            if precision == "direccion" and not cp_lugar:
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

    def coordenadas(self, consulta: str) -> tuple[float, float] | None:
        """(latitud, longitud) de un texto libre, sin validar provincia (lo usa la API de la web)."""
        datos = self._consultar("buscar", consulta)
        return (float(datos[0]["lat"]), float(datos[0]["lon"])) if datos else None

    def codigo_postal_inverso(self, latitud: float, longitud: float) -> str | None:
        """CP del punto (geocodificación inversa)."""
        datos = self._consultar("inversa", f"{latitud:.6f},{longitud:.6f}")
        cp = ((datos or {}).get("address") or {}).get("postcode") if isinstance(datos, dict) else None
        return cp if cp and len(cp) == 5 and cp.isdigit() else None

    # ------------------------------------------------------------ interno
    def _consultar(self, tipo: str, consulta: str) -> Any:
        """Respuesta de la caché o, si no está, de la web. Formato: {lat, lon, address: {postcode, city}}."""
        clave = f"{tipo}:{consulta}"
        if clave in self._cache:
            return self._cache[clave]
        if not self.activo:
            return None
        with self._lock:
            try:
                if tipo == "buscar":
                    datos = self.navegador.buscar(consulta)
                else:
                    lat, lon = (float(v) for v in consulta.split(","))
                    datos = self.navegador.inversa(lat, lon)
            except Exception:  # noqa: BLE001 - navegador o red caídos: no se cachea, se reintentará
                return None
            self._cache[clave] = datos
            self._pendientes += 1
            if self._pendientes >= 1:  # el servicio puede pararse en cualquier momento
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


@lru_cache
def get_geocodificador() -> Geocodificador:
    s = get_settings()
    navegador = NavegadorGPS(s.geocodificacion_url, s.geocodificacion_navegador, s.geocodificacion_pausa)
    return Geocodificador(s.geocache_path, navegador, s.geocodificacion_activa)
