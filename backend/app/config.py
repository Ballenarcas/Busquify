from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = f"sqlite:///{(DATA_DIR / 'warehouse' / 'busquify.db').as_posix()}"
    raw_data_dir: Path = DATA_DIR / "raw"
    warehouse_dir: Path = DATA_DIR / "warehouse"

    # Servicios HTTP (ver app/servicios.py): un wrapper por fuente y el conversor.
    wrapper_urls: dict[str, str] = {
        "canarias": "http://127.0.0.1:8101",
        "catalunya": "http://127.0.0.1:8102",
        "valenciana": "http://127.0.0.1:8103",
    }
    conversor_url: str = "http://127.0.0.1:8100"
    # Los wrappers solo sirven ficheros dentro de estas carpetas.
    wrapper_roots: list[Path] = [DATA_DIR / "raw", BASE_DIR / "demo"]

    # Geocodificación con Selenium sobre coordenadas-gps.com.
    geocoder_url: str = "https://www.coordenadas-gps.com/"
    geocoder_navegador: str = "edge"  # edge | chrome | firefox
    geocoder_pausa: float = 2.0  # segundos mínimos entre búsquedas web
    geocoder_cache: Path = DATA_DIR / "warehouse" / "geocache.json"

    def ensure_directories(self) -> None:
        self.raw_data_dir.mkdir(parents=True, exist_ok=True)
        self.warehouse_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
