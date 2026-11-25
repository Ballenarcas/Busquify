"""Selenium sobre https://www.coordenadas-gps.com/ (material de apoyo de la asignatura).

La página tiene un campo ``#address`` y dos funciones JS:
  - ``codeAddress()``: dirección -> rellena ``#latitude`` y ``#longitude`` y reescribe
    ``#address`` con la dirección normalizada ("Calle Cuenca, 89, 46007 Valencia, España").
  - ``myReverseGeocode(lat, lon)``: coordenadas -> escribe la dirección en ``#address``.
Si no encuentra nada lanza un ``alert``.

Se llaman por JavaScript para no tener que aceptar el banner de consentimiento que tapa el
formulario. Sin WebGL (navegador sin ventana) el mapa de la página no se crea y su código falla
antes de rellenar los campos, así que se sustituye por objetos vacíos.
"""

import re
import threading
import time
from typing import Any

ESPERA = 15  # segundos máximos por búsqueda

_PREPARAR = """
window.gl_map = window.gl_map || {setCenter: function(){}, setZoom: function(){}};
window.gl_marker = window.gl_marker || {setLngLat: function(){ return this; }};
window.gl_popup = window.gl_popup || {setHTML: function(){ return this; }, addTo: function(){ return this; }};
window.alert = function(m){ window.__alerta = m; };
window.__alerta = null;
document.getElementById('latitude').value = '';
document.getElementById('longitude').value = '';
"""
_BUSCAR = _PREPARAR + "document.getElementById('address').value = arguments[0]; codeAddress();"
_INVERSA = _PREPARAR + "document.getElementById('address').value = ''; myReverseGeocode(arguments[0], arguments[1], '');"
_LEER = """
var r = {lat: document.getElementById('latitude').value, lon: document.getElementById('longitude').value,
         direccion: document.getElementById('address').value, alerta: window.__alerta};
return (r.alerta || (r.lat && r.lon && r.direccion)) ? r : null;
"""
_LEER_INVERSA = """
var d = document.getElementById('address').value;
return (window.__alerta || d) ? {direccion: d, alerta: window.__alerta} : null;
"""


def interpretar(direccion: str) -> dict[str, str | None]:
    """'Calle Cuenca, 89, 46007 Valencia, España' -> {'postcode': '46007', 'city': 'Valencia'}."""
    for parte in reversed(direccion.split(",")):
        if m := re.fullmatch(r"\s*(\d{5})\s+(.+?)\s*", parte):
            return {"postcode": m.group(1), "city": m.group(2)}
    partes = [p.strip() for p in direccion.split(",") if p.strip()]
    return {"postcode": None, "city": partes[0] if partes else None}


class NavegadorGPS:
    """Un navegador sin ventana reutilizado para todas las consultas, con pausa entre ellas."""

    def __init__(self, url: str, navegador: str = "edge", pausa: float = 2.0) -> None:
        self.url = url
        self.navegador = navegador
        self.pausa = pausa
        self._driver = None
        self._ultima = 0.0
        self._lock = threading.Lock()

    def buscar(self, consulta: str) -> list[dict[str, Any]]:
        """[] si la web no encuentra la dirección; si no, una lista con un resultado."""
        r = self._ejecutar(_BUSCAR, _LEER, consulta)
        if not r or r["alerta"]:
            return []
        return [{"lat": r["lat"], "lon": r["lon"], "address": interpretar(r["direccion"])}]

    def inversa(self, latitud: float, longitud: float) -> dict[str, Any] | None:
        r = self._ejecutar(_INVERSA, _LEER_INVERSA, latitud, longitud)
        if not r or r["alerta"]:
            return None
        return {"lat": latitud, "lon": longitud, "address": interpretar(r["direccion"])}

    def cerrar(self) -> None:
        if self._driver is not None:
            try:
                self._driver.quit()
            finally:
                self._driver = None

    # ------------------------------------------------------------ interno
    def _abrir(self):
        from selenium import webdriver

        if self.navegador == "chrome":
            opciones = webdriver.ChromeOptions()
            opciones.add_argument("--headless=new")
            driver = webdriver.Chrome(options=opciones)
        elif self.navegador == "firefox":
            opciones = webdriver.FirefoxOptions()
            opciones.add_argument("-headless")
            driver = webdriver.Firefox(options=opciones)
        else:
            opciones = webdriver.EdgeOptions()
            opciones.add_argument("--headless=new")
            driver = webdriver.Edge(options=opciones)
        driver.get(self.url)
        self._driver = driver
        return driver

    def _ejecutar(self, accion: str, lectura: str, *args: Any) -> dict[str, Any] | None:
        """Lanza la acción y espera el resultado. None si se agota la espera; lanza si el navegador falla."""
        from selenium.common.exceptions import TimeoutException, WebDriverException
        from selenium.webdriver.support.ui import WebDriverWait

        with self._lock:
            espera = self._ultima + self.pausa - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            try:
                driver = self._driver or self._abrir()
                driver.execute_script(accion, *args)
                return WebDriverWait(driver, ESPERA).until(lambda d: d.execute_script(lectura))
            except TimeoutException:
                return None
            except WebDriverException:
                self.cerrar()  # navegador caído: se abrirá otro en la siguiente consulta
                raise
            finally:
                self._ultima = time.monotonic()
