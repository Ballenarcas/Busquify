"""Geocodificación con un scraper Selenium sobre el visor de CartoCiudad (IGN/CNIG), con caché en disco.

No se usa ninguna API de geocodificación: un navegador real (Chrome o Edge, controlado con
Selenium) abre https://www.cartociudad.es/visor/, escribe la dirección en el buscador, elige el
candidato del municipio buscado y lee lo que muestra la pantalla (texto del candidato y
coordenadas del globo del mapa). El visor no muestra el CP: el de una calle se obtiene por
geocodificación inversa de sus coordenadas en gps-coordinates.net, también leyendo la pantalla.

- Cada consulta se guarda en data/cache/geocode_web.json ('visor|search|texto|municipio'):
  la segunda carga del mismo fichero no abre el navegador, y la caché se versiona para que la
  demo sea instantánea.
- Se cachean también los "no encontrado", para no repetir búsquedas que ya fallaron. Los errores
  del navegador o de red (tiempo agotado, web caída) NO se cachean: se reintentan en otra carga.
- El navegador solo se arranca si hace falta (primera consulta que no está en la caché).
- Geocodificación inversa (CP de unas coordenadas: CV y calles encontradas en el visor):
  https://www.gps-coordinates.net/ (se rellenan latitud y longitud, se pulsa "Get Address" y se lee
  el CP de la dirección que muestra). Clave en la caché: 'reverse|lat,lon'. Ese navegador solo se
  abre si hace falta una inversa que no está en la caché.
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
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import Any

from ...config import get_settings

log = logging.getLogger(__name__)

URL_CARTOCIUDAD = "https://www.cartociudad.es/visor/"
PREFIJO_VISOR = "visor|"  # claves de la caché del scraper del visor (lectura de pantalla)
URL_GPS = "https://www.gps-coordinates.net/"  # solo para la geocodificación inversa
INTERVALO = 1.0  # segundos mínimos entre búsquedas, para no saturar la web
ESPERA_MAX = 15.0  # segundos máximos esperando a que la web muestre el resultado
# Una calle encontrada con otro nombre de "ciudad" se acepta si está a menos de esto del centro del
# municipio: la web etiqueta muchas calles con el barrio o la entidad de población
# ('La Cuesta' en vez de 'San Cristóbal de La Laguna'), no con el municipio.
DISTANCIA_MAX_KM = 3.0
# Cuando gps-coordinates.net no encuentra nada devuelve el país entero: no es un resultado.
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


def _crear_driver(navegador: str, headless: bool):
    """Navegador controlado con Selenium."""
    # Import aquí: sin Selenium instalado se puede cargar todo lo que ya esté en la caché.
    from selenium import webdriver

    opciones = webdriver.EdgeOptions() if navegador == "edge" else webdriver.ChromeOptions()
    if headless:
        opciones.add_argument("--headless=new")
    opciones.add_argument("--window-size=1280,900")
    opciones.add_argument("--lang=es-ES")
    opciones.add_argument("--disable-notifications")
    # 'eager': no espera a que carguen todos los anuncios de la página, solo el HTML.
    opciones.page_load_strategy = "eager"
    # Selenium Manager (incluido en Selenium 4.6+) descarga solo el driver del navegador.
    if navegador == "edge":
        driver = webdriver.Edge(options=opciones)
    else:
        driver = webdriver.Chrome(options=opciones)
    driver.set_page_load_timeout(30)
    return driver


class ScraperCartoCiudad:
    """Controla un navegador con Selenium sobre el visor de CartoCiudad (IGN/CNIG) y lee la PANTALLA.

    1. Escribe la dirección en el buscador del visor y espera la lista de candidatos que muestra
       el autocompletado (#m-ignsearchlocator-results-list).
    2. Lee cada candidato tal como se ve ('CALLE HERO 19, Santa Cruz de Tenerife',
       'Tacoronte, Santa Cruz de Tenerife (Municipio)'...) y pulsa el primero del municipio buscado.
    3. Lee las coordenadas del globo (popup) que el visor muestra en el mapa ('Lon: ... Lat: ...').
       Si el candidato es un municipio, el visor solo centra el mapa: se activa su herramienta
       "Obtener dirección en un punto del mapa", se pulsa el centro del mapa y se leen las
       coordenadas del globo que aparece.

    El visor no muestra el código postal: ese dato lo aporta la geocodificación inversa con
    gps-coordinates.net (ScraperGpsCoordinates), también leyendo su pantalla.
    """

    ENTRADA = "m-ignsearchlocator-search-input"
    LIMPIAR = "m-ignsearchlocator-clean-button"
    RESULTADOS = "m-ignsearchlocator-results"
    PUNTO = "m-ignsearchlocator-locate-button"  # "Obtener dirección en un punto del mapa"
    PUNTO_ACTIVO = "rgb(113, 167, 211)"  # color del botón cuando la herramienta está activa

    def __init__(self, navegador: str = "chrome", headless: bool = True) -> None:
        self.navegador = "edge" if navegador.lower() == "edge" else "chrome"
        self.headless = headless
        self._driver = None

    def _abrir(self):
        if self._driver is None:
            self._driver = _crear_driver(self.navegador, self.headless)
            self._cargar_pagina()
        return self._driver

    def _cargar_pagina(self) -> None:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait

        self._driver.get(URL_CARTOCIUDAD)
        WebDriverWait(self._driver, 30).until(EC.element_to_be_clickable((By.ID, self.ENTRADA)))
        WebDriverWait(self._driver, 30).until(EC.presence_of_element_located((By.ID, self.LIMPIAR)))

    def cerrar(self) -> None:
        if self._driver is not None:
            try:
                self._driver.quit()
            except Exception:  # noqa: BLE001 - al cerrar da igual el motivo
                pass
            self._driver = None

    def buscar(self, texto: str, municipio: str | None = None) -> dict[str, Any] | None:
        """Lugar del primer candidato del municipio buscado (o el primero, sin municipio). None si
        el visor no encuentra nada o ningún candidato es de ese municipio."""
        from selenium.webdriver.common.by import By

        texto = re.sub(r"(,\s*España)+$", "", texto.strip())  # con el país el visor no encuentra nada
        d = self._abrir()
        try:
            self._limpiar()
            d.find_element(By.ID, self.ENTRADA).send_keys(texto)
            candidatos = self._leer_candidatos()
            elegido = _elegir_candidato(candidatos, municipio, texto)
            if not elegido:
                return None
            antes = self._textos_globo()
            self._pulsar(d.find_element(By.ID, elegido["id"]))
            punto = self._esperar_globo(antes, ESPERA_GLOBO)
            if punto is None:
                # Municipio, CP, población...: el visor centra el mapa sin globo. Se pide la
                # dirección del centro del mapa con la herramienta del propio visor.
                punto = self._punto_central()
        except ErrorScraper:
            self._recuperar()
            raise
        except Exception as e:  # noqa: BLE001 - cualquier fallo de Selenium: se reintentará
            self._recuperar()
            raise ErrorScraper(str(e)) from e
        return _lugar_visor(elegido, *punto)

    # ------------------------------------------------------------ interno
    def _limpiar(self) -> None:
        """Vacía el buscador y cierra los globos de búsquedas anteriores."""
        from selenium.webdriver.common.by import By

        d = self._driver
        for cerrar in d.find_elements(By.CSS_SELECTOR, ".m-popup .m-popup-closer"):
            if cerrar.is_displayed():
                self._pulsar(cerrar)
        self._pulsar(d.find_element(By.ID, self.LIMPIAR))
        d.find_element(By.ID, self.ENTRADA).clear()

    def _leer_candidatos(self) -> list[dict[str, Any]]:
        """Candidatos que muestra el autocompletado cuando la lista deja de cambiar ([] si dice
        'No se han encontrado resultados')."""
        from selenium.webdriver.common.by import By

        d = self._driver
        limite = time.monotonic() + ESPERA_MAX
        anterior, desde = None, time.monotonic()
        while time.monotonic() < limite:
            caja = d.find_element(By.ID, self.RESULTADOS)
            html = caja.get_attribute("innerHTML") or ""
            if html != anterior:
                anterior, desde = html, time.monotonic()
            elif html.strip() and time.monotonic() - desde >= ESTABLE:
                if caja.find_elements(By.CLASS_NAME, "m-ignsearchlocator-noresults"):
                    return []
                return [c for c in (_candidato_visor(li.get_attribute("id"),
                                                     li.find_element(By.ID, "info").text, li.text)
                                    for li in caja.find_elements(By.TAG_NAME, "li")) if c]
            time.sleep(0.2)
        raise ErrorScraper(f"El visor de CartoCiudad no ha mostrado candidatos en {ESPERA_MAX:.0f} s")

    def _textos_globo(self) -> set[str]:
        from selenium.webdriver.common.by import By

        return {p.text for p in self._driver.find_elements(By.CSS_SELECTOR, ".m-popup") if p.is_displayed()}

    def _esperar_globo(self, antes: set[str], segundos: float) -> tuple[float, float] | None:
        """(lat, lon) del globo nuevo que muestra el visor ('Lon: -16.40 / Lat: 28.47')."""
        limite = time.monotonic() + segundos
        while time.monotonic() < limite:
            for texto in self._textos_globo() - antes:
                punto = _coordenadas_globo(texto)
                if punto:
                    return punto
            time.sleep(0.2)
        return None

    def _punto_central(self) -> tuple[float, float]:
        """Activa "Obtener dirección en un punto del mapa", pulsa el centro del mapa y lee el globo."""
        from selenium.webdriver.common.action_chains import ActionChains
        from selenium.webdriver.common.by import By

        d = self._driver
        boton = d.find_element(By.ID, self.PUNTO)
        if (boton.value_of_css_property("color") or "").replace("rgba", "rgb").replace(", 1)", ")") != self.PUNTO_ACTIVO:
            self._pulsar(boton)
        time.sleep(1.0)  # el mapa termina de moverse hasta el lugar elegido
        antes = self._textos_globo()
        mapa = d.find_element(By.CSS_SELECTOR, ".ol-viewport")
        ActionChains(d).move_to_element(mapa).click().perform()  # centro del mapa
        punto = self._esperar_globo(antes, ESPERA_MAX)
        if punto is None:
            raise ErrorScraper("El visor no ha mostrado las coordenadas del centro del mapa")
        return punto

    def _pulsar(self, elemento) -> None:
        from selenium.common.exceptions import ElementClickInterceptedException, ElementNotInteractableException

        try:
            elemento.click()
        except (ElementClickInterceptedException, ElementNotInteractableException):
            self._driver.execute_script("arguments[0].click();", elemento)

    def _recuperar(self) -> None:
        """Tras un error se recarga el visor (o se reabre el navegador) para la siguiente búsqueda."""
        try:
            self._cargar_pagina()
        except Exception:  # noqa: BLE001
            self.cerrar()


ESPERA_GLOBO = 4.0  # segundos esperando el globo de un candidato con portal o calle
ESTABLE = 1.2  # segundos que la lista de candidatos debe quedarse quieta para darla por buena
# Etiquetas que el visor pone detrás de los candidatos que no son calles.
ETIQUETAS_SIN_CALLE = {"municipio", "poblacion", "provincia", "comunidad autonoma", "toponimo"}


def _candidato_visor(id_: str | None, info: str | None, texto: str | None) -> dict[str, Any] | None:
    """Candidato tal como lo muestra el visor -> {id, tipo, calle, muni}.

    'CALLE HERO 19, Santa Cruz de Tenerife'              -> calle, municipio tras la última coma
    'CALLE QUART (MAS DEL PLATA), Mas del Plata (Cabra del Camp)' -> municipio entre paréntesis al final
    'Tacoronte, Santa Cruz de Tenerife' + '(Municipio)'  -> municipio (antes de la coma)
    '08031'                                              -> código postal
    Los comercios y servicios ('ÓPTICA ETICA [CALLE ...]') no se usan.
    """
    info = (info or "").replace('"', "'").strip()
    if not id_ or not info or "[" in info:
        return None
    etiqueta = (texto or "").replace('"', "'").strip()[len(info):].strip()
    etiqueta = _clave_espacios(etiqueta.strip("() "))
    if re.fullmatch(r"\d{5}", info):
        return {"id": id_, "tipo": "codpost", "calle": None, "muni": None, "cp": info}
    if etiqueta in ETIQUETAS_SIN_CALLE:
        return {"id": id_, "tipo": etiqueta, "calle": None, "muni": info.split(",")[0].strip(), "cp": None}
    m = re.search(r"\(([^()]+)\)\s*$", info)
    if m:
        muni, calle = m.group(1).strip(), info[:m.start()].split(",")[0].strip()
    elif "," in info:
        calle, muni = (p.strip() for p in info.rsplit(",", 1))
    else:
        calle, muni = info, None
    return {"id": id_, "tipo": "callejero", "calle": calle or None, "muni": muni, "cp": None}


def _clave_espacios(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto)
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).lower().split())


def _coordenadas_globo(texto: str | None) -> tuple[float, float] | None:
    """'...\nLon: -16.400322\nLat: 28.474538' -> (28.474538, -16.400322)."""
    lon = re.search(r"Lon:\s*(-?\d+(?:\.\d+)?)", texto or "")
    lat = re.search(r"Lat:\s*(-?\d+(?:\.\d+)?)", texto or "")
    return (float(lat.group(1)), float(lon.group(1))) if lat and lon else None


def _elegir_candidato(candidatos: Any, municipio: str | None, texto: str | None = None) -> dict[str, Any] | None:
    """Primer candidato del municipio buscado (sin municipio, cualquiera). Entre ellos se prefiere
    el que tiene el número de portal buscado ('CALLE CENTRE 10' antes que 'CALLE CENTRE 11')."""
    if not isinstance(candidatos, list):
        return None
    validos = [c for c in candidatos
               if not municipio or (c.get("muni") and _mismo_municipio(municipio, c["muni"]))]
    numero = re.search(r"(?<!\w)(\d+)(?!\w)", (texto or "").split(",")[0])
    if numero:
        mismo = next((c for c in validos if re.search(rf"(?<!\w){numero.group(1)}(?!\w)", c.get("calle") or "")), None)
        if mismo:
            return mismo
    return validos[0] if validos else None


def _lugar_visor(candidato: dict[str, Any], latitud: float, longitud: float) -> dict[str, Any]:
    """Candidato elegido + coordenadas del globo -> lugar en el formato que validan el
    Geocodificador y la caché: 'CALLE HERO 19, Santa Cruz de Tenerife, Spain' (sin CP: el visor no
    lo muestra; lo añade después la inversa), 'Tacoronte, Spain' o '08031, Spain'."""
    calle = candidato.get("calle") if candidato.get("tipo") == "callejero" else None
    muni, cp = candidato.get("muni"), candidato.get("cp")
    partes = [p for p in (calle, " ".join(p for p in (cp, muni) if p)) if p]
    return {"lat": latitud, "lon": longitud, "direccion": ", ".join([*partes, "Spain"]),
            "address": {"postcode": cp, "city": muni}, "tipo": candidato.get("tipo")}


class ScraperGpsCoordinates:
    """Controla un navegador con Selenium sobre gps-coordinates.net, solo para la geocodificación
    inversa (CP de unas coordenadas, CV), que el visor de CartoCiudad no tiene."""

    def __init__(self, navegador: str = "chrome", headless: bool = True) -> None:
        self.navegador = navegador.lower()
        self.headless = headless
        self._driver = None

    # --------------------------------------------------------- navegador
    def _abrir(self):
        if self._driver is not None:
            return self._driver
        self._driver = _crear_driver(self.navegador, self.headless)
        self._cargar_pagina()
        return self._driver

    def _cargar_pagina(self) -> None:
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as EC
        from selenium.webdriver.support.ui import WebDriverWait

        self._driver.get(URL_GPS)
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
        # Los navegadores no se abren hasta la primera consulta que no está en la caché.
        self.scraper = ScraperCartoCiudad(navegador, headless)
        self.inverso = ScraperGpsCoordinates(navegador, headless)
        self._lock = threading.Lock()
        self._ultima = 0.0
        self._cache: dict[str, Any] = {}
        self._pendientes = 0
        if cache_path.is_file():
            self._cache = json.loads(cache_path.read_text(encoding="utf-8"))
            # Se olvidan las búsquedas antiguas de gps-coordinates.net ('search|...', ya solo se usa
            # para la inversa) y las inversas fuera de España (el "New York" de ejemplo de la página).
            # Tampoco valen las de la versión anterior del scraper ('cartociudad|...'), que leía las
            # respuestas internas de la página en vez de la pantalla.
            malos = [k for k, v in self._cache.items() if not k.startswith(PREFIJO_VISOR)
                     and not (k.startswith("reverse|") and (v is None or _en_espana(v.get("direccion"))))]
            for k in malos:
                del self._cache[k]
            self._pendientes = len(malos)

    # ------------------------------------------------------------------ API
    def buscar(self, calle: str | None, municipio: str | None, cp: str | None,
               provincia: str | None, provincia_codigo: str | None) -> Resultado | None:
        """Coordenadas de una dirección usando todos los datos que hay (calle, número, CP,
        municipio y provincia). Se prueban varias búsquedas, de la más precisa a la menos, y
        cada resultado se valida antes de aceptarlo:

        - Siempre: si trae CP, debe ser de la provincia esperada.
        - Dirección: no ser solo un CP o un municipio entero, el nombre de la calle debe
          coincidir con el buscado y el municipio debe ser el del registro (o estar a <= 3 km de
          su centro: barrios con otro nombre). El CP es lo que menos pesa: si la web da otro, se acepta.
        - Municipio (aproximado): debe ser ese municipio (o ese CP), no un sitio con su nombre.

        Si no encuentra la dirección, vale la primera aproximación al municipio.
        """
        candidata = None  # calle encontrada con otra "ciudad": se decide al conocer el centro del municipio
        for precision, texto in _intentos(calle, municipio, cp, provincia):
            datos = self._consultar(texto, municipio)
            if not datos:
                continue
            lugar = datos[0]
            cp_lugar = (lugar.get("address") or {}).get("postcode")
            cp_lugar = cp_lugar if cp_lugar and len(cp_lugar) == 5 and cp_lugar.isdigit() else None
            if provincia_codigo and cp_lugar and cp_lugar[:2] != provincia_codigo:
                continue
            if precision == "direccion":
                if not cp_lugar or _es_solo_cp(lugar):
                    # Sin CP o solo el CP ("08031, Spain"): la web no ha encontrado la calle.
                    continue
                if municipio and _es_solo_municipio(lugar, municipio):
                    continue  # la web no conoce la calle y devuelve el municipio
                if not _misma_calle(calle, lugar):
                    continue  # ha encontrado otra calle
                ciudad = (lugar.get("address") or {}).get("city")
                if municipio and ciudad and not _mismo_municipio(municipio, ciudad) and cp_lugar != cp:
                    # Otra "ciudad" y otro CP: calle homónima o calle de un barrio del municipio.
                    # Si esa "ciudad" es otro municipio (tabla INE), es otra calle: se descarta.
                    if not _otro_municipio(municipio, ciudad):
                        candidata = candidata or (lugar, cp_lugar, ciudad)
                    continue
                return Resultado(float(lugar["lat"]), float(lugar["lon"]), cp_lugar, "direccion")
            if not _es_localidad(lugar, municipio, cp):
                continue  # p. ej. 'Barcelona (Bungalows), ... Torroella de Montgrí'
            if candidata:
                c_lugar, c_cp, c_ciudad = candidata
                km = _distancia_km(float(c_lugar["lat"]), float(c_lugar["lon"]), float(lugar["lat"]), float(lugar["lon"]))
                if km <= DISTANCIA_MAX_KM:
                    return Resultado(float(c_lugar["lat"]), float(c_lugar["lon"]), c_cp, "direccion",
                                     nota=f"Calle encontrada en '{c_ciudad}', a {km:.1f} km del centro de "
                                          f"'{municipio}': se acepta como dirección del municipio")
                candidata = None
            return Resultado(float(lugar["lat"]), float(lugar["lon"]), cp_lugar, "municipio")
        return None

    def buscar_texto(self, texto: str) -> tuple[float, float] | None:
        """Coordenadas de un texto libre (lo usa el endpoint /buscar del conversor)."""
        datos = self._consultar(texto)
        return (float(datos[0]["lat"]), float(datos[0]["lon"])) if datos else None

    def codigo_postal_inverso(self, latitud: float, longitud: float) -> str | None:
        """CP de unas coordenadas (geocodificación inversa con gps-coordinates.net)."""
        clave = f"reverse|{latitud:.6f},{longitud:.6f}"
        lugar = self._pedir(clave, f"{latitud:.6f},{longitud:.6f}",
                            lambda: self.inverso.inversa(latitud, longitud))
        cp = ((lugar or {}).get("address") or {}).get("postcode") if isinstance(lugar, dict) else None
        return cp if cp and len(cp) == 5 and cp.isdigit() else None

    # ------------------------------------------------------------ interno
    def _consultar(self, texto: str, municipio: str | None = None) -> Any:
        """Resultado del visor de CartoCiudad para un texto, con caché: [lugar] o [] (no encontrado),
        donde lugar = {"lat", "lon", "direccion", "address": {"postcode", "city"}}.
        Clave: 'visor|search|texto|municipio' (el municipio elige el candidato).

        El visor no muestra el CP: si el lugar es una calle, se completa con la geocodificación
        inversa de sus coordenadas (gps-coordinates.net, con su propia caché).
        """
        clave = f"{PREFIJO_VISOR}search|{' '.join(texto.split()).casefold()}"
        clave += f"|{' '.join(municipio.split()).casefold()}" if municipio else ""

        def pedir():
            lugar = self.scraper.buscar(texto, municipio)
            return [lugar] if lugar else []

        datos = self._pedir(clave, texto, pedir)
        if not datos or datos[0].get("tipo") != "callejero" or (datos[0].get("address") or {}).get("postcode"):
            return datos
        lugar = datos[0]
        cp = self.codigo_postal_inverso(float(lugar["lat"]), float(lugar["lon"]))
        if not cp:
            return datos
        calle, _, resto = lugar["direccion"].partition(", ")
        return [{**lugar, "direccion": f"{calle}, {cp} {resto}", "address": {**lugar["address"], "postcode": cp}}]

    def _pedir(self, clave: str, texto: str, pedir) -> Any:
        """Valor de la caché o, si no está, el de pedir() (al navegador), que se guarda."""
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
                datos = pedir()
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

    def ver_navegador(self, visible: bool) -> None:
        """Muestra u oculta la ventana del navegador (casilla del formulario de carga, para la demo).
        Si cambia el modo, se cierran los navegadores abiertos: la siguiente consulta los reabre así."""
        with self._lock:
            for scraper in (self.scraper, self.inverso):
                if scraper.headless == visible:
                    scraper.cerrar()
                    scraper.headless = not visible

    def cerrar(self) -> None:
        """Guarda la caché y cierra los navegadores."""
        self.guardar()
        self.scraper.cerrar()
        self.inverso.cerrar()


def _intentos(calle: str | None, municipio: str | None, cp: str | None,
              provincia: str | None) -> list[tuple[str, str]]:
    """Búsquedas a probar, sin repetir ninguna. Prioridad: calle > provincia > municipio > CP.

    1. La calle (tal cual, con la 'i' catalana separada y sin número) con municipio y provincia;
       el CP se añade después, solo como ayuda.
    2. La calle solo con la provincia (por si el municipio no cuadra).
    3. Sin calle: municipio y provincia, luego CP y municipio, y por último solo el CP.
    """
    def unir(*partes):
        return ", ".join(p for p in (*partes, "España") if p)

    intentos = []
    if calle and (municipio or cp or provincia):
        variantes = [calle]
        # Conjunción catalana pegada ('Aguilerai Martí', 'Costai Cuxart'): no se separa al cargar
        # porque es ambiguo ('Pelai', 'Antoni'), pero se prueba también separada.
        variantes.append(re.sub(r"\b(\w{3,}[aeo])i (?=[A-ZÀ-Ý])", r"\1 i ", calle))
        variantes.append(re.sub(r"\s+\d[\d\-]*\w?$", "", calle).strip())  # número inexistente
        for v in variantes:
            if not v:
                continue
            if municipio:
                intentos.append(("direccion", unir(v, municipio, provincia)))
            if cp:
                intentos.append(("direccion", unir(v, " ".join(p for p in (cp, municipio) if p), provincia)))
        # Sin el tipo de vía ('Calle Real 132' -> 'Real 132'): la web puede tenerla como 'Camino Real'.
        # Sin provincia: con menos palabras el autocompletado de CartoCiudad acierta más.
        tipo = re.match(r"([^\W\d_]+)\.?\s+(?:(?:dels|del|de)\s+|d')?(?=\S)", calle, re.I)
        if tipo and _clave(tipo.group(1)) in TIPOS_VIA and (municipio or cp):
            sin_tipo = calle[tipo.end():]
            if municipio:
                intentos.append(("direccion", unir(sin_tipo, municipio)))
            if cp:
                intentos.append(("direccion", unir(sin_tipo, " ".join(p for p in (cp, municipio) if p))))
        if provincia:
            intentos.append(("direccion", unir(calle, provincia)))
    if municipio:
        intentos.append(("municipio", unir(municipio, provincia)))
        if cp:
            intentos.append(("municipio", unir(f"{cp} {municipio}", provincia)))
    if cp:
        intentos.append(("municipio", unir(cp)))
    vistos = set()
    return [(p, t) for p, t in intentos if not (t.casefold() in vistos or vistos.add(t.casefold()))]


# Tipos de vía, otras palabras y partículas: no sirven para saber si la calle encontrada es la buscada.
TIPOS_VIA = {
    "calle", "c", "cl", "carrer", "cr", "avenida", "avda", "av", "avd", "avinguda", "paseo", "pso", "pg",
    "passeig", "plaza", "pza", "pl", "placa", "placeta", "ronda", "rda", "rambla", "rbla", "camino",
    "cami", "travesia", "trav", "travessera", "carretera", "ctra", "urbanizacion", "urb", "via",
    "glorieta", "pasaje", "passatge", "ptge", "poligono", "pol", "sector", "barrio", "bo",
}
# Separadas de TIPOS_VIA porque quitarlas del principio cambiaría la calle ('Sant Joan', 'Doctor Fleming').
OTRAS_PALABRAS = {"dr", "doctor", "sant", "santa", "san", "sn", "s", "n", "no", "num", "bajo", "baixos", "local"}
PARTICULAS = {"de", "del", "dels", "la", "las", "los", "les", "el", "els", "l", "d", "i", "y", "en", "a"}


def _palabras_calle(texto: str | None) -> set[str]:
    """Palabras significativas del nombre de una calle ('Carrer de la Rectoria 6' -> {'rectoria'})."""
    t = unicodedata.normalize("NFKD", texto or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return {p for p in re.split(r"[^a-z0-9]+", t)
            if p and not p.isdigit() and p not in TIPOS_VIA | OTRAS_PALABRAS and p not in PARTICULAS and len(p) > 1}


def _parecidas(a: str, b: str) -> bool:
    if a == b or (min(len(a), len(b)) >= 4 and (a in b or b in a)):
        return True
    return min(len(a), len(b)) >= 4 and SequenceMatcher(None, a, b).ratio() >= 0.8


def _misma_calle(calle: str | None, lugar: dict[str, Any]) -> bool:
    """True si la calle que devuelve la web es la buscada (comparten una palabra significativa).

    Tolera tildes, artículos, tipos de vía en otro idioma ('Calle'/'Carrer') y erratas leves.
    Si no hay palabras con las que comparar, no se descarta.
    """
    buscadas = _palabras_calle(calle)
    # La calle puede no ser la primera parte: 'Super 365, Travessera de Gràcia, 84, 08006 Barcelona, Spain'.
    # Se miran todas menos el país y la del CP y la población.
    partes = [p for p in (lugar.get("direccion") or "").split(",")[:-1] if not re.search(r"\b\d{5}\b", p)]
    encontradas = set().union(*(_palabras_calle(p) for p in partes)) if partes else set()
    if not buscadas or not encontradas:
        return True
    return any(_parecidas(a, b) for a in buscadas for b in encontradas)


def _otro_municipio(municipio: str, ciudad: str) -> bool:
    """True si 'ciudad' es un municipio distinto de 'municipio' según la tabla del INE.

    'El Sauzal' frente a 'Tacoronte' -> True (son dos municipios). 'La Cuesta' frente a
    'San Cristóbal de La Laguna' -> False ('La Cuesta' es un barrio, no está en la tabla).
    Si alguno de los dos no está en la tabla no se puede saber: False.
    """
    from ...dominio.normalizacion import municipio_por_nombre

    esperado = next((m for m in (municipio_por_nombre(p) for p in municipio.split("/")) if m), None)
    encontrado = municipio_por_nombre(ciudad)
    return bool(esperado and encontrado and esperado[0] != encontrado[0])


def _es_solo_cp(lugar: dict[str, Any]) -> bool:
    """'08031, Spain': la web solo ha localizado el código postal."""
    primera = ((lugar.get("direccion") or "").split(",") or [""])[0].strip()
    return bool(re.fullmatch(r"\d{5}", primera))


def _es_localidad(lugar: dict[str, Any], municipio: str | None, cp: str | None) -> bool:
    """True si el resultado de una búsqueda por municipio o CP es ese municipio o ese CP."""
    direccion = lugar.get("direccion") or ""
    primera = re.sub(r"^\d{5}\s*", "", direccion.split(",")[0].strip())
    if "(" in primera:
        return False  # un sitio con el nombre del municipio, no el municipio
    cp_lugar = (lugar.get("address") or {}).get("postcode")
    if cp and cp_lugar == cp:
        return True
    ciudad = (lugar.get("address") or {}).get("city")
    if municipio:
        return any(_clave(x) and _clave(x) == _clave(y) for x in municipio.split("/") for y in (primera, ciudad or "")) \
            or bool(primera and _mismo_municipio(municipio, primera))
    return not primera  # solo el CP: '08031, Spain'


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
