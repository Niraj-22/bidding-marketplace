from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://marketplace:marketplace@localhost:5433/marketplace"
    jwt_secret: str = "dev-insecure-secret-change-me-0123456789"
    jwt_ttl_hours: int = 24 * 7
    cookie_secure: bool = False

    # Auction rules. Both are fixed by the brief: a bid in the last 2 minutes adds 2 minutes.
    anti_snipe_window_seconds: int = 120
    anti_snipe_extension_seconds: int = 120
    closer_interval_seconds: float = 1.0

    # Seed the demo catalogue automatically when the database is empty.
    seed_on_start: bool = False
    # Lets an admin re-seed from the UI (fresh auction end times). Demo servers only: it wipes all data.
    allow_reseed: bool = False

    # --- AI (all optional: without them every AI feature falls back, the app still works) ---
    # Providers are chosen by config alone: "groq", "ollama", "openai_compat" or "none".
    llm_provider: str = "groq"
    llm_model: str = ""  # empty = the preset default for the chosen provider
    llm_base_url: str = ""  # only used by "openai_compat" / to override a preset
    llm_api_key: str = ""  # for "openai_compat"; groq uses GROQ_API_KEY
    groq_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434/v1"
    llm_timeout_seconds: float = 12.0

    # "fastembed" (in-process ONNX model, works offline), "ollama" or "none".
    embed_provider: str = "fastembed"
    embed_model: str = ""
    embed_dim: int = 384


@lru_cache
def get_settings() -> Settings:
    return Settings()
