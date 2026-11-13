"""Geocodificación con Selenium sobre https://www.coordenadas-gps.com/.

Por detrás la página consulta OpenCage; aquí solo se automatiza el formulario.

La página tiene un campo ``#address`` y la función JS ``codeAddress()``, que
rellena ``#latitude`` y ``#longitude`` (o lanza un ``alert`` si no encuentra la
dirección). Se invoca por JavaScript para no tener que aceptar el banner de
consentimiento que tapa el formulario.
"""

import threading
import time

_ESPERA_RESULTADO = 15

# Sin WebGL (headless) el mapa de la página no se crea y el callback falla antes
# de rellenar los campos: se sustituye por objetos vacíos.
_BUSCAR = """
window.gl_map = window.gl_map || {setCenter: function(){}, setZoom: function(){}};
window.gl_marker = window.gl_marker || {setLngLat: function(){ return this; }};
document.getElementById('latitude').value = '';
document.getElementById('longitude').value = '';
document.getElementById('address').value = arguments[0];
codeAddress();
"""

_LEER = """
var lat = document.getElementById('latitude').value;
var lon = document.getElementById('longitude').value;
return lat && lon ? [lat, lon] : null;
"""


class GeocodificadorWeb:
    def __init__(self, url: str, navegador: str = "edge", pausa: float = 2.0) -> None:
        self.url = url
        self.navegador = navegador
        self.pausa = pausa
        self._driver = None
        self._ultima = 0.0
        self._lock = threading.Lock()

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

    def buscar(self, direccion: str) -> tuple[float, float] | None:
        """(lat, lon); ``None`` si la web no la encuentra. Lanza si falla el navegador."""

        from selenium.common.exceptions import (
            NoAlertPresentException,
            TimeoutException,
            UnexpectedAlertPresentException,
            WebDriverException,
        )
        from selenium.webdriver.support.ui import WebDriverWait

        with self._lock:
            espera = self._ultima + self.pausa - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            try:
                driver = self._driver or self._abrir()
                driver.execute_script(_BUSCAR, direccion)
                valores = WebDriverWait(driver, _ESPERA_RESULTADO).until(
                    lambda d: d.execute_script(_LEER)
                )
                return float(valores[0]), float(valores[1])
            except (UnexpectedAlertPresentException, TimeoutException):
                try:
                    self._driver.switch_to.alert.accept()
                except (NoAlertPresentException, WebDriverException, AttributeError):
                    pass
                return None
            except WebDriverException:
                self.cerrar()
                raise
            finally:
                self._ultima = time.monotonic()

    def cerrar(self) -> None:
        if self._driver is not None:
            try:
                self._driver.quit()
            finally:
                self._driver = None
