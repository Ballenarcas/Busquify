"""Arranca todos los servicios del diagrama de arquitectura, cada uno en su proceso:

    python -m app.lanzador            (desde backend/)

  Conversor de coordenadas   http://127.0.0.1:8100/docs
  Wrapper_CAN (JSON)         http://127.0.0.1:8101/docs
  Wrapper_CAT (XML)          http://127.0.0.1:8102/docs
  Wrapper_CV  (CSV)          http://127.0.0.1:8103/docs
  API de búsqueda y de carga http://127.0.0.1:8000  (web) y /docs

Las variables de entorno (GEOCODIFICACION_ACTIVA, DATABASE_URL...) pasan a todos. Ctrl+C los para.
"""

import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

from .config import get_settings

API_URL = "http://127.0.0.1:8000"


def servicios() -> list[tuple[str, str, str]]:
    s = get_settings()
    return [
        ("Conversor de coordenadas", "app.servicios.conversor:app", s.conversor_url),
        ("Wrapper_CAN (JSON)", "app.servicios.wrappers.canarias:app", s.wrapper_urls["canarias"]),
        ("Wrapper_CAT (XML)", "app.servicios.wrappers.catalunya:app", s.wrapper_urls["catalunya"]),
        ("Wrapper_CV (CSV)", "app.servicios.wrappers.valenciana:app", s.wrapper_urls["valenciana"]),
        ("API de búsqueda y carga", "app.main:app", API_URL),
    ]


def main() -> int:
    procesos = []
    for nombre, destino, url in servicios():
        partes = urlparse(url)
        procesos.append(subprocess.Popen(
            [sys.executable, "-m", "uvicorn", destino, "--host", partes.hostname or "127.0.0.1",
             "--port", str(partes.port), "--log-level", "warning"],
            cwd=Path(__file__).resolve().parents[1],
        ))
        print(f"  {nombre:<26} {url}/docs")
    print(f"\nWeb: {API_URL}   ·   Ctrl+C para parar todos los servicios.")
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
