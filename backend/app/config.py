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
    # Servicios del diagrama de arquitectura (python -m app.lanzador los arranca todos).
    conversor_url: str = "http://127.0.0.1:8100"
    wrapper_urls: dict[str, str] = {
        "canarias": "http://127.0.0.1:8101",
        "catalunya": "http://127.0.0.1:8102",
        "valenciana": "http://127.0.0.1:8103",
    }
    # Carpetas de las que un wrapper puede servir ficheros (además del dataset de data/raw).
    wrapper_roots: list[Path] = [DATA_DIR / "raw", DATA_DIR / "demo", DATA_DIR / "pruebas"]
    # Geocodificación (paso 4). GEOCODIFICACION_ACTIVA=false la desactiva (tests, cargas sin red):
    # entonces solo se usa lo que ya esté en la caché.
    geocodificacion_activa: bool = True
    # Selenium sobre coordenadas-gps.com; navegador: edge (por defecto), chrome o firefox.
    geocodificacion_url: str = "https://www.coordenadas-gps.com/"
    geocodificacion_navegador: str = "edge"
    geocodificacion_pausa: float = 2.0  # segundos entre búsquedas
    geocache_path: Path = DATA_DIR / "cache" / "geocode.json"
    # Clasificación del ámbito de las entidades de Catalunya con IA: proveedor 'gemini' (por
    # defecto, con GEMINI_API_KEY) o 'claude' (con ANTHROPIC_API_KEY). Sin clave o con
    # CLASIFICACION_IA_ACTIVA=false se usa el ámbito por defecto (o el que ya esté en la caché).
    clasificacion_ia_proveedor: str = "gemini"
    gemini_api_key: str | None = None
    anthropic_api_key: str | None = None
    clasificacion_ia_activa: bool = True
    clasificacion_ia_modelo: str | None = None  # None: gemini-3.5-flash / claude-opus-5-5
    ambito_por_defecto_cat: str = "VOLUNTARIADO_Y_PARTICIPACION_COMUNITARIA"
    ambitos_cache_path: Path = DATA_DIR / "cache" / "ambitos.json"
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
