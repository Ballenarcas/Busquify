"""Geocodificación con un scraper Selenium sobre la web gps-coordinates.net, con caché en disco.

No se usa ninguna API de geocodificación: un navegador real (Chrome, Edge o Firefox, controlado
con Selenium) abre https://www.gps-coordinates.net/, escribe la dirección en el formulario,
pulsa "Get GPS Coordinates" y lee lo que la página muestra:

- ``#latitude`` y ``#longitude``: coordenadas.
- ``#address``: la dirección que ha encontrado la web, p. ej. "Calle el Drago, 38207 La Cuesta, Spain".
  De ahí se sacan el CP (5 dígitos) y la población que sigue al CP (que puede ser un barrio).

Para el CP de unas coordenadas (geocodificación inversa, CV) se rellenan latitud y longitud y se
pulsa "Get Address".

- Cada consulta se guarda en data/cache/geocode_web.json: la segunda carga del mismo fichero no
  abre el navegador, y la caché se versiona para que la demo sea instantánea.
- Se cachean también los "no encontrado", para no repetir búsquedas que ya fallaron. Los errores
  del navegador o de red (tiempo agotado, web caída) NO se cachean: se reintentan en otra carga.
- El navegador solo se arranca si hace falta (primera consulta que no está en la caché).
"""

import atexit
import json
import logging
import math
import re
import threading
import time
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from ...config import get_settings

log = logging.getLogger(__name__)

URL_WEB = "https://www.gps-coordinates.net/"
INTERVALO = 1.0  # segundos mínimos entre búsquedas, para no saturar la web
ESPERA_MAX = 15.0  # segundos máximos esperando a que la web muestre el resultado
# Una calle encontrada con otro nombre de "ciudad" se acepta si está a menos de esto del centro del
# municipio: la web etiqueta muchas calles con el barrio o la entidad de población
# ('La Cuesta' en vez de 'San Cristóbal de La Laguna'), no con el municipio.
DISTANCIA_MAX_KM = 3.0
# Cuando la web no encuentra nada devuelve el país entero (centro de España): no es un resultado.
PAISES = {"spain", "espana"}


@dataclass
class Resultado:
    latitud: float
    longitud: float
    codigo_postal: str | None
    precision: str  # "direccion" | "municipio"
    nota: str | None = None  # aviso para el informe (p. ej. calle aceptada por cercanía)


class ErrorScraper(Exception):
    """La web no ha respondido como se esperaba (no se cachea: se reintentará)."""


class ScraperGpsCoordinates:
    """Controla un navegador con Selenium sobre gps-coordinates.net."""

    def __init__(self, navegador: str = "chrome", headless: bool = True) -> None:
        self.navegador = navegador.lower()
        self.headless = headless
        self._driver = None

    # --------------------------------------------------------- navegador
    def _abrir(self):
        if self._driver is not None:
            return self._driver
        # Import aquí: sin Selenium instalado se puede cargar todo lo que ya esté en la caché.
        from selenium import webdriver

        if self.navegador == "firefox":
            opciones = webdriver.FirefoxOptions()
            if self.headless:
                opciones.add_argument("-headless")
        else:
            opciones = webdriver.EdgeOptions() if self.navegador == "edge" else webdriver.ChromeOptions()
            if self.headless:
                opciones.add_argument("--headless=new")
            opciones.add_argument("--window-size=1280,900")
            opciones.add_argument("--lang=es-ES")
            opciones.add_argument("--disable-notifications")
        # 'eager': no espera a que carguen todos los anuncios de la página, solo el HTML.
        opciones.page_load_strategy = "eager"
        # Selenium Manager (incluido en Selenium 4.6+) descarga solo el driver del navegador.
        if self.navegador == "firefox":
            driver = webdriver.Firefox(options=opciones)
        elif self.navegador == "edge":
            driver = webdriver.Edge(options=opciones)
        else:
            driver = webdriver.Chrome(options=opciones)
        driver.set_page_load_timeout(30)
        self._driver = driver
        self._cargar_pagina()
        return driver

    def _cargar_pagina(self) -> None:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait

        self._driver.get(URL_WEB)
        WebDriverWait(self._driver, 30).until(EC.presence_of_element_located((By.ID, "address")))
        # La página tarda un poco en tener lista su función de búsqueda (y el mapa).
        WebDriverWait(self._driver, 30).until(
            lambda d: d.execute_script("return typeof codeAddress === 'function' && typeof codeLatLng === 'function'"))
        # La web crea el mapa la primera vez que #map_canvas aparece en pantalla y, al crearlo,
        # rellena el formulario con su ejemplo ("New York"). Si eso pasa al pulsar el botón, pisa
        # el resultado. Se fuerza aquí a que el mapa se cree y se espera a que el formulario se asiente.
        WebDriverWait(self._driver, 30).until(lambda d: d.execute_script("return document.readyState") == "complete")
        self._driver.execute_script("document.getElementById('map_canvas').scrollIntoView(); window.scrollBy(0, 1);")
        WebDriverWait(self._driver, 15).until(lambda d: d.execute_script("return window.appeared === 1"))
        self._esperar_formulario_estable()
        self._quitar_banner()

    def _esperar_formulario_estable(self, segundos: float = 1.0, maximo: float = 10.0) -> None:
        """Espera a que #address, #latitude y #longitude no cambien durante 'segundos'."""
        leer = ("return ['address','latitude','longitude']"
                ".map(i => (document.getElementById(i) || {}).value).join('|')")
        limite = time.monotonic() + maximo
        anterior, desde = self._driver.execute_script(leer), time.monotonic()
        while time.monotonic() < limite:
            time.sleep(0.25)
            actual = self._driver.execute_script(leer)
            if actual != anterior:
                anterior, desde = actual, time.monotonic()
            elif time.monotonic() - desde >= segundos:
                return

    def _quitar_banner(self) -> None:
        """Quita el aviso de cookies sin aceptar nada: tapa el formulario y bloquearía los clics."""
        self._driver.execute_script(
            "document.querySelectorAll('.fc-consent-root, .fc-dialog-overlay').forEach(e => e.remove());"
            "document.body.style.overflow = 'auto';")

    def cerrar(self) -> None:
        if self._driver is not None:
            try:
                self._driver.quit()
            except Exception:  # noqa: BLE001 - al cerrar da igual el motivo
                pass
            self._driver = None

    # ----------------------------------------------------------- acciones
    def buscar(self, texto: str) -> dict[str, Any] | None:
        """Coordenadas y dirección de un texto. None si la web no lo encuentra."""
        from selenium.webdriver.common.by import By

        d = self._abrir()
        try:
            self._quitar_banner()
            campo = d.find_element(By.ID, "address")
            # Se vacían los campos de resultado para saber cuándo llega el nuevo.
            d.execute_script("document.getElementById('latitude').value='';"
                             "document.getElementById('longitude').value='';"
                             "try { fromPlace = 0; } catch (e) {}")
            campo.clear()
            campo.send_keys(texto)
            self._pulsar(By.XPATH, "//button[contains(., 'Get GPS Coordinates')]")
            if not self._esperar(lambda: d.find_element(By.ID, "latitude").get_attribute("value")
                                 and d.find_element(By.ID, "address").get_attribute("value") != texto):
                return None  # la web ha mostrado un aviso de "no encontrado"
            lat = d.find_element(By.ID, "latitude").get_attribute("value")
            lon = d.find_element(By.ID, "longitude").get_attribute("value")
            direccion = d.find_element(By.ID, "address").get_attribute("value")
            if not _en_espana(direccion):
                # Todas las búsquedas son de España: otra cosa (p. ej. el "New York" de ejemplo
                # de la página) es un fallo del scraper, no un "no encontrado". No se cachea.
                raise ErrorScraper(f"La web ha devuelto un lugar fuera de España: '{direccion}'")
        except ErrorScraper:
            self._recuperar()
            raise
        except Exception as e:  # noqa: BLE001 - cualquier fallo de Selenium: se reintentará
            self._recuperar()
            raise ErrorScraper(str(e)) from e
        return _interpretar(lat, lon, direccion)

    def inversa(self, latitud: float, longitud: float) -> dict[str, Any] | None:
        """Dirección (con su CP) de unas coordenadas."""
        from selenium.webdriver.common.by import By

        d = self._abrir()
        try:
            self._quitar_banner()
            for campo_id, valor in (("latitude", f"{latitud:.6f}"), ("longitude", f"{longitud:.6f}")):
                campo = d.find_element(By.ID, campo_id)
                campo.clear()
                campo.send_keys(valor)
            d.execute_script("document.getElementById('address').value='';")
            self._pulsar(By.XPATH, "//button[contains(., 'Get Address') and contains(@onclick, 'codeLatLng')]")

            def listo():
                v = d.find_element(By.ID, "address").get_attribute("value")
                return v and "finding address" not in v.lower()

            if not self._esperar(listo):
                return None
            direccion = d.find_element(By.ID, "address").get_attribute("value")
            if not _en_espana(direccion):
                raise ErrorScraper(f"La web ha devuelto un lugar fuera de España: '{direccion}'")
        except ErrorScraper:
            self._recuperar()
            raise
        except Exception as e:  # noqa: BLE001
            self._recuperar()
            raise ErrorScraper(str(e)) from e
        return _interpretar(f"{latitud}", f"{longitud}", direccion)

    # ------------------------------------------------------------ interno
    def _pulsar(self, por, selector) -> None:
        from selenium.common.exceptions import ElementClickInterceptedException

        boton = self._driver.find_element(por, selector)
        try:
            boton.click()
        except ElementClickInterceptedException:
            # Algún anuncio o capa tapa el botón: se pulsa con JavaScript.
            self._driver.execute_script("arguments[0].click();", boton)

    def _esperar(self, condicion) -> bool:
        """Espera el resultado. False si la web muestra un aviso (alert) de "no encontrado"."""
        from selenium.common.exceptions import NoAlertPresentException, UnexpectedAlertPresentException

        limite = time.monotonic() + ESPERA_MAX
        while time.monotonic() < limite:
            try:
                alerta = self._driver.switch_to.alert
                alerta.accept()
                return False
            except NoAlertPresentException:
                pass
            try:
                if condicion():
                    return True
            except UnexpectedAlertPresentException:
                continue
            time.sleep(0.25)
        raise ErrorScraper(f"La web no ha respondido en {ESPERA_MAX:.0f} s")

    def _recuperar(self) -> None:
        """Tras un error se recarga la página (o se reabre el navegador) para la siguiente búsqueda."""
        try:
            self._cargar_pagina()
        except Exception:  # noqa: BLE001
            self.cerrar()


def _en_espana(direccion: str | None) -> bool:
    """True si la dirección que muestra la web termina en el país España ('..., Spain')."""
    partes = [p.strip() for p in (direccion or "").split(",") if p.strip()]
    return bool(partes) and _clave(partes[-1]) in PAISES


def _fuera_de_espana(valor: Any) -> bool:
    """True si un valor de la caché es un lugar (o lista de lugares) que no está en España."""
    lugares = valor if isinstance(valor, list) else [valor]
    return any(isinstance(l, dict) and not _en_espana(l.get("direccion")) for l in lugares)


def _interpretar(lat: str | None, lon: str | None, direccion: str | None) -> dict[str, Any] | None:
    """Convierte lo leído en la página al formato que usa el geocodificador (y que se cachea)."""
    try:
        latitud, longitud = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    direccion = (direccion or "").strip()
    partes = [p.strip() for p in direccion.split(",") if p.strip()]
    # Solo el país ("Spain"): la web no ha encontrado la dirección y devuelve el centro de España.
    if not partes or (len(partes) == 1 and _clave(partes[0]) in PAISES):
        return None
    m = re.search(r"\b(\d{5})\b(?:\s+([^,]+))?", direccion)
    cp = m.group(1) if m else None
    ciudad = m.group(2).strip() if m and m.group(2) else None
    return {"lat": latitud, "lon": longitud, "direccion": direccion,
            "address": {"postcode": cp, "city": ciudad}}


class Geocodificador:
    def __init__(self, cache_path: Path, activo: bool, navegador: str = "chrome",
                 headless: bool = True) -> None:
        self.cache_path = cache_path
        self.activo = activo
        self.scraper = ScraperGpsCoordinates(navegador, headless)
        self._lock = threading.Lock()
        self._ultima = 0.0
        self._cache: dict[str, Any] = {}
        self._pendientes = 0
        if cache_path.is_file():
            self._cache = json.loads(cache_path.read_text(encoding="utf-8"))
            # Resultados fuera de España guardados por versiones anteriores (el "New York" de
            # ejemplo de la página): se olvidan para volver a consultarlos.
            malos = [k for k, v in self._cache.items() if _fuera_de_espana(v)]
            for k in malos:
                del self._cache[k]
            self._pendientes = len(malos)

    # ------------------------------------------------------------------ API
    def buscar(self, calle: str | None, municipio: str | None, cp: str | None,
               provincia: str | None, provincia_codigo: str | None) -> Resultado | None:
        """Busca primero la dirección completa y, si falla, el municipio (resultado aproximado).

        Se descarta cualquier resultado cuyo CP no sea de la provincia esperada: evita colocar
        una calle homónima de otra provincia.
        """
        intentos = []
        if calle and (municipio or cp):
            localidad = " ".join(p for p in (cp, municipio) if p)
            intentos.append(("direccion", ", ".join(p for p in (calle, localidad, provincia, "España") if p)))
        if municipio:
            # El municipio con su provincia (desambigua municipios homónimos).
            intentos.append(("municipio", ", ".join(p for p in (municipio, provincia, "España") if p)))
        elif cp:
            intentos.append(("municipio", f"{cp}, España"))

        candidata = None  # calle encontrada con otra "ciudad": se decide al conocer el centro del municipio
        for precision, texto in intentos:
            datos = self._consultar("search", texto)
            if not datos:
                continue
            lugar = datos[0]
            cp_lugar = (lugar.get("address") or {}).get("postcode")
            cp_lugar = cp_lugar if cp_lugar and len(cp_lugar) == 5 and cp_lugar.isdigit() else None
            if provincia_codigo and cp_lugar and cp_lugar[:2] != provincia_codigo:
                continue
            if precision == "direccion" and not cp_lugar:
                # Las calles que encuentra la web vienen con CP; sin él suele ser una zona entera.
                continue
            if precision == "direccion" and municipio and _es_solo_municipio(lugar, municipio):
                # La web no conoce la calle y devuelve el municipio: no es una dirección exacta.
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

    def buscar_texto(self, texto: str) -> tuple[float, float] | None:
        """Coordenadas de un texto libre (lo usa el endpoint /api/geocode)."""
        datos = self._consultar("search", texto)
        if not datos:
            return None
        return float(datos[0]["lat"]), float(datos[0]["lon"])

    def codigo_postal_inverso(self, latitud: float, longitud: float) -> str | None:
        """CP del punto (geocodificación inversa)."""
        datos = self._consultar("reverse", f"{latitud:.6f},{longitud:.6f}")
        cp = ((datos or {}).get("address") or {}).get("postcode") if isinstance(datos, dict) else None
        return cp if cp and len(cp) == 5 and cp.isdigit() else None

    # ------------------------------------------------------------ interno
    def _consultar(self, tipo: str, texto: str) -> Any:
        """Resultado de la web para una búsqueda ('search') o inversa ('reverse'), con caché.

        Formato (igual en la caché): search -> [lugar] o [] ; reverse -> lugar o None, donde
        lugar = {"lat", "lon", "direccion", "address": {"postcode", "city"}}.
        """
        clave = f"{tipo}|{' '.join(texto.split()).casefold()}"
        if clave in self._cache:
            return self._cache[clave]
        if not self.activo:
            return None
        with self._lock:
            if clave in self._cache:
                return self._cache[clave]
            espera = INTERVALO - (time.monotonic() - self._ultima)
            if espera > 0:
                time.sleep(espera)
            try:
                if tipo == "reverse":
                    lat, lon = (float(x) for x in texto.split(","))
                    datos = self.scraper.inversa(lat, lon)
                else:
                    lugar = self.scraper.buscar(texto)
                    datos = [lugar] if lugar else []
            except ErrorScraper as e:
                log.warning("Geocodificación web fallida para '%s': %s", texto, e)
                return None  # No se cachea: se reintentará en la próxima carga.
            except Exception as e:  # noqa: BLE001 - p. ej. Selenium o el navegador no instalados
                log.error("No se puede usar el navegador para geocodificar (%s). "
                          "Se desactiva la geocodificación web en esta ejecución.", e)
                self.activo = False
                return None
            finally:
                self._ultima = time.monotonic()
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

    def cerrar(self) -> None:
        """Guarda la caché y cierra el navegador."""
        self.guardar()
        self.scraper.cerrar()


def _clave(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto)
    return re.sub(r"[^a-z0-9]", "", "".join(c for c in t if not unicodedata.combining(c)).lower())


def _mismo_municipio(esperado: str, obtenido: str) -> bool:
    """Comparación tolerante: 'La Laguna' ~ 'San Cristóbal de La Laguna', 'Alacant/Alicante' ~ 'Alicante'."""
    obtenido_k = _clave(obtenido)
    return any(_clave(p) and (_clave(p) in obtenido_k or obtenido_k in _clave(p)) for p in esperado.split("/"))


def _es_solo_municipio(lugar: dict[str, Any], municipio: str) -> bool:
    """True si la web ha devuelto el municipio entero ('San Cristóbal de La Laguna, Canary Islands, Spain')."""
    direccion = lugar.get("direccion") or ""
    primera = direccion.split(",")[0].strip()
    primera = re.sub(r"^\d{5}\s+", "", primera)  # '38200 San Cristóbal de La Laguna'
    return bool(primera) and _mismo_municipio(municipio, primera)


def _distancia_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia en km entre dos puntos (fórmula del haversine)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(a))


@lru_cache
def get_geocodificador() -> Geocodificador:
    s = get_settings()
    g = Geocodificador(s.geocache_path, s.geocodificacion_activa, s.geocodificador_navegador,
                       s.geocodificador_headless)
    atexit.register(g.cerrar)
    return g
