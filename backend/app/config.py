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

    app_name: str = "Busquify - Buscador de entidades"
    version: str = "0.1.0"
    api_prefix: str = "/api"
    database_url: str = f"sqlite:///{(DATA_DIR / 'warehouse' / 'busquify.db').as_posix()}"
    raw_data_dir: Path = DATA_DIR / "raw"
    warehouse_dir: Path = DATA_DIR / "warehouse"
    coordinates_service_url: str | None = None
    # Geocodificación (paso 4). GEOCODIFICACION_ACTIVA=false la desactiva (tests, cargas sin red):
    # entonces solo se usa lo que ya esté en la caché.
    geocodificacion_activa: bool = True
    nominatim_url: str = "https://nominatim.openstreetmap.org"
    geocache_path: Path = DATA_DIR / "cache" / "geocode.json"
    cors_origins: list[str] = ["*"]

    @property
    def frontend_dir(self) -> Path:
        return BASE_DIR / "frontend"

    def ensure_directories(self) -> None:
        self.raw_data_dir.mkdir(parents=True, exist_ok=True)
        self.warehouse_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
