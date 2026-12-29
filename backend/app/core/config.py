from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "1.0.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="REPLILAB_", extra="ignore")

    database_url: SecretStr
    # Origini esatte, separate da virgola, ammesse anche su rete privata (ADR-008).
    private_origins: str = ""
    artifacts_dir: Path = Path("/data/artifacts")
    secret_key_file: Path = Path("/data/keys/secret.key")
    # Amministratore locale. La password arriva da .env e non ha un valore nel codice.
    admin_username: str = "admin"
    admin_password: SecretStr | None = None
    # Modello locale servito da Ollama; vuoto = analisi solo con regole.
    llm_model: str = ""
    llm_base_url: str = "http://host.docker.internal:11434"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
