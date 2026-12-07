"""Arranca todos los servicios del diagrama de arquitectura, cada uno en su proceso y su puerto
(como si estuvieran en servidores distintos):

    python -m app.lanzador            (desde backend/)

  Web (front-end)            http://127.0.0.1:8000
  API de búsqueda            http://127.0.0.1:8001/docs
  API de carga               http://127.0.0.1:8002/docs
  Wrapper_CAN (JSON)         http://127.0.0.1:8101/docs
  Wrapper_CAT (XML)          http://127.0.0.1:8102/docs
  Wrapper_CV  (CSV)          http://127.0.0.1:8103/docs
  Conversor de coordenadas   http://127.0.0.1:8100/docs

Las variables de entorno (GEOCODIFICACION_ACTIVA, DATABASE_URL...) pasan a todos. HOST=0.0.0.0
los abre a la red (máquina virtual). Ctrl+C los para.
"""

import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

from .config import get_settings


def servicios() -> list[tuple[str, str, str]]:
    s = get_settings()
    return [
        ("Conversor de coordenadas", "app.servicios.conversor:app", s.conversor_url),
        ("Wrapper_CAN (JSON)", "app.servicios.wrappers.canarias:app", s.wrapper_urls["canarias"]),
        ("Wrapper_CAT (XML)", "app.servicios.wrappers.catalunya:app", s.wrapper_urls["catalunya"]),
        ("Wrapper_CV (CSV)", "app.servicios.wrappers.valenciana:app", s.wrapper_urls["valenciana"]),
        ("API de carga", "app.api_carga:app", s.carga_url),
        ("API de búsqueda", "app.api_busqueda:app", s.busqueda_url),
        ("Web (front-end)", "app.web:app", s.web_url),
    ]


def main() -> int:
    procesos = []
    for nombre, destino, url in servicios():
        partes = urlparse(url)
        procesos.append(subprocess.Popen(
            [sys.executable, "-m", "uvicorn", destino, "--host", get_settings().host,
             "--port", str(partes.port), "--log-level", "warning"],
            cwd=Path(__file__).resolve().parents[1],
        ))
        print(f"  {nombre:<26} {url}" + ("" if destino == "app.web:app" else "/docs"))
    web = get_settings().web_url
    print(f"\nBúsqueda: {web}   ·   Carga: {web}/load.html   ·   Ctrl+C para parar todos los servicios.")
    try:
        for proceso in procesos:
            proceso.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for proceso in procesos:
            proceso.terminate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
