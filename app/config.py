"""
app/config.py
=============
Central application configuration — ONE source of truth for settings & secrets.

We use pydantic-settings: it reads values from environment variables and/or a
.env file, validates their TYPES, and exposes them as a normal Python object.
Secrets (like SECRET_KEY) live in .env (gitignored), never in code.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Tell pydantic-settings to also read from a local .env file, and to ignore
    # any extra variables it doesn't know about (so the app won't crash on them).
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # --- Database ---
    # A sensible local default; overridden by DATABASE_URL in .env if present.
    database_url: str = (
        "postgresql+psycopg2://notif_user:notif_pass@localhost:5433/notifications"
    )

    # --- Redis (Pub/Sub for real-time fan-out) ---
    redis_url: str = "redis://localhost:6379/0"

    # --- Kafka (durable event backbone) ---
    kafka_bootstrap_servers: str = "localhost:9092"

    # --- Auth / JWT ---
    # NO default: the app REFUSES to start unless a SECRET_KEY is provided.
    # Fail-fast is safer than silently running with a guessable secret.
    secret_key: str
    algorithm: str = "HS256"  # HMAC-SHA256: signs with our shared secret
    access_token_expire_minutes: int = 30  # tokens are short-lived


# A single, importable settings instance. Field names map case-insensitively to
# env vars (secret_key <- SECRET_KEY). Created once at import, reused everywhere.
settings = Settings()
