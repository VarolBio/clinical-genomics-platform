from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://cgplatform:cgplatform@localhost:5432/clinical_genomics"
    reference_build: str = "GRCh38"
    log_level: str = "INFO"
    anthropic_api_key: str | None = None
    llm_provider: str = "auto"


settings = Settings()
