"""Arranca los tres wrappers y el conversor de coordenadas para la demo.

    python -m app.servicios

Cada servicio es un proceso uvicorn independiente con su documentación OpenAPI
en ``/docs``. Ctrl+C los detiene todos.
"""

import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

from .config import get_settings


def servicios() -> list[tuple[str, str, str]]:
    settings = get_settings()
    urls = settings.wrapper_urls
    return [
        ("Conversor de coordenadas", "app.conversor:app", settings.conversor_url),
        ("Wrapper_CAN", "app.wrappers.canarias:app", urls["canarias"]),
        ("Wrapper_CAT", "app.wrappers.catalunya:app", urls["catalunya"]),
        ("Wrapper_CV", "app.wrappers.valenciana:app", urls["valenciana"]),
    ]


def main() -> int:
    procesos = []
    for nombre, destino, url in servicios():
        partes = urlparse(url)
        procesos.append(
            subprocess.Popen(
                [
                    sys.executable, "-m", "uvicorn", destino,
                    "--host", partes.hostname or "127.0.0.1",
                    "--port", str(partes.port),
                    "--log-level", "warning",
                ],
                cwd=Path(__file__).resolve().parents[1],
            )
        )
        print(f"  {nombre:<26} {url}/docs")
    print("\nServicios en marcha. Ctrl+C para detenerlos.")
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
