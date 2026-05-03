"""
Central configuration loaded from environment variables.

TODO (Platform / D4 coordination):
  - Add Keycloak issuer URL, audience, and JWKS settings when auth is wired.
  - Add Vault or secret-manager paths for DB and Kafka credentials (never commit secrets).

Members: extend Settings with fields your service needs; keep defaults safe for local dev only.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings — override via .env (see .env.example)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        protected_namespaces=("settings_",),
    )

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "INFO"

    # PostgreSQL (member: DB track)
    database_url: str = "postgresql+asyncpg://d2:d2@localhost:5432/d2_vitals"
    pg_ssl_required: bool = False

    # Kafka (member: streaming track)
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_topic_vitals_raw: str = "vitals.raw"
    kafka_topic_vitals_scored: str = "vitals.scored"
    kafka_topic_alerts: str = "alerts"
    kafka_consumer_group: str = "d2-scoring-workers"
    kafka_security_protocol: str = "PLAINTEXT"  # SSL | SASL_SSL | PLAINTEXT
    kafka_ssl_cafile: str | None = None
    kafka_ssl_certfile: str | None = None
    kafka_ssl_keyfile: str | None = None

    # ML (member: ML track) — path to checkpoint or artifact registry URI
    model_checkpoint_path: str = "./checkpoints/model.pt"
    model_version: str = "dev"

    # Observability — port the worker exposes Prometheus metrics on. Set to 0 to disable.
    worker_metrics_port: int = 8001


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton for FastAPI Depends() or workers."""
    return Settings()


def sync_database_url(url: str) -> str:
    """Convert an async SQLAlchemy URL to its sync form (used by the migration runner)."""
    return url.replace("+asyncpg", "").replace("+psycopg", "")
