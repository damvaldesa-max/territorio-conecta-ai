"""Configuración central. Todas las credenciales se leen desde variables de entorno."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    app_name: str = "Territorio Conecta AI"
    environment: str = "development"
    institution_name: str = "Institución de Educación Superior"
    default_country: str = "CL"

    # Base de datos: PostgreSQL+PostGIS+pgvector en Docker; SQLite solo para desarrollo/pruebas sin Docker.
    database_url: str = "sqlite:///./storage/territorio.db"

    # Seguridad
    secret_key: str = "cambiar-en-produccion"
    access_token_minutes: int = 60 * 8
    automation_token_days: int = 365
    admin_email: str = "admin@territorio.local"
    admin_password: str = ""
    cors_origins: str = "http://localhost:3000"

    # Almacenamiento de archivos
    storage_dir: Path = Path("./storage")
    max_upload_mb: int = 25

    # Fuentes externas
    nominatim_url: str = "https://nominatim.openstreetmap.org"
    nominatim_email: str = ""  # Recomendado por la política de uso de Nominatim
    # Mapa local (python -m app.mapa_local): topes de empresas SII por búsqueda
    sii_max_results: int = 5000
    sii_max_comuna: int = 1000
    # Solo se usa Overpass si no existe el mapa local. Lista separada por comas: se prueban en orden (los servidores públicos suelen estar saturados)
    overpass_url: str = ("https://overpass.kumi.systems/api/interpreter,"
                         "https://overpass.private.coffee/api/interpreter")
    overpass_timeout_s: int = 60
    google_places_api_key: str = ""
    # Tope de solicitudes por búsqueda (cada solicitud tiene costo en Google Cloud)
    google_places_max_requests: int = 500
    http_user_agent: str = "TerritorioConectaAI/0.1 (plataforma de vinculacion academica)"
    website_enrichment_enabled: bool = True

    # IA
    anthropic_api_key: str = ""
    llm_provider: str = "anthropic"  # anthropic | none
    llm_model: str = "claude-opus-5-5"
    llm_effort: str = "medium"
    embeddings_provider: str = "local"  # local | voyage | openai
    embeddings_dim: int = 1024
    voyage_api_key: str = ""
    voyage_model: str = "voyage-3.5"
    openai_api_key: str = ""
    openai_embeddings_model: str = "text-embedding-3-small"

    # Automatizaciones (n8n / Make) — opcional
    webhook_url: str = ""
    webhook_secret: str = ""

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")

    @property
    def llm_enabled(self) -> bool:
        return self.llm_provider == "anthropic" and bool(self.anthropic_api_key)


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.storage_dir.mkdir(parents=True, exist_ok=True)
    return s
