from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _normalize_sqlite_url(url: str) -> str:
    """Fix common macOS mistake: sqlite+pysqlite:///Users/... needs four slashes."""
    prefix = "sqlite+pysqlite:///"
    if not url.startswith(prefix) or url.startswith("sqlite+pysqlite:////"):
        return url
    path_part = url[len(prefix) :]
    # Relative paths (./file.db) are valid with three slashes
    if path_part.startswith("."):
        return url
    # Absolute paths written with three slashes (Users/... or /Users/...)
    if path_part.startswith("Users/") or path_part.startswith("/"):
        return "sqlite+pysqlite:////" + path_part.lstrip("/")
    return url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://cgplatform:cgplatform@localhost:5432/clinical_genomics"
    reference_build: str = "GRCh38"
    log_level: str = "INFO"
    anthropic_api_key: str | None = None
    llm_provider: str = "auto"

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: object) -> object:
        if isinstance(value, str):
            return _normalize_sqlite_url(value)
        return value


settings = Settings()
