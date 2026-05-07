"""
Central configuration loaded from environment variables.

TODO (Platform / D4 coordination):
  - Add Keycloak issuer URL, audience, and JWKS settings when auth is wired.
  - Add Vault or secret-manager paths for DB and Kafka credentials (never commit secrets).

Members: extend Settings with fields your service needs; keep defaults safe for local dev only.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Self

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve `.env` from repo root (`medical_d2/`), not the process cwd, so uvicorn
# picks up DATABASE_URL reliably when launched from IDE or elsewhere.
_REPO_ROOT = Path(__file__).resolve().parents[2]
_DOTENV_PATH = _REPO_ROOT / ".env"


class Settings(BaseSettings):
    """Application settings — override via .env at repo root (see .env.example).

    Shell / OS environment variables override values from `.env`. If DATABASE_URL
    never changes after edits, check there is no `DATABASE_URL` set in your shell.
    """

    model_config = SettingsConfigDict(
        env_file=str(_DOTENV_PATH),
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

    # InfluxDB 2.x (optional) — high-frequency vitals; used when URL + token are set.
    # Docker Compose sets http://influxdb:8086 inside the stack; on the host use http://127.0.0.1:8086.
    influx_url: str | None = None
    influx_org: str = "d2"
    influx_bucket: str = "vitals"
    influx_token: str | None = None

    # ML (member: ML track) — paths to checkpoints or artifact registry URIs
    # MLP: current risk level (0/1/2)
    model_checkpoint_path: str = "./checkpoints/risk_level_mlp.pt"
    # LSTM: future risk level 30 minutes ahead (set to empty string to disable)
    model_lstm_checkpoint_path: str = "./checkpoints/risk_level_lstm_vitaldb.pt"
    model_version: str = "0.1.0"
    # Worker: insert into model_predictions when risk_level changes, and at least this
    # often (seconds) while the level is unchanged. Set to 0 for change-only (no heartbeat).
    model_prediction_snapshot_interval_sec: int = 3600

    @property
    def influx_configured(self) -> bool:
        """True when the streaming worker should write vitals points to InfluxDB."""
        return bool(
            (self.influx_url or "").strip()
            and (self.influx_token or "").strip()
        )

    # Observability
    worker_metrics_enabled: bool = True
    worker_metrics_host: str = "0.0.0.0"
    worker_metrics_port: int = 8001

    # Optional Keycloak checks (D4 will supply values)
    keycloak_well_known_url: str | None = None

    # Auth — OIDC/PKCE session management (session_id stored in secure cookie)
    session_secret_key: str = "dev-key-not-secure"  # MUST override in production via SESSION_SECRET_KEY env var
    cors_allow_origins: str = "http://localhost:3000"  # Override via CORS_ALLOW_ORIGINS (comma-separated)
    socketio_require_auth: bool = True
    socketio_allow_origins: str | None = None  # Override via SOCKETIO_ALLOW_ORIGINS env var

    @model_validator(mode="after")
    def ensure_asyncpg_driver_in_database_url(self) -> Self:
        """SQLAlchemy AsyncEngine requires asyncpg. Supabase / dashboards often paste
        bare `postgresql://…`, which SQLAlchemy maps to sync psycopg2 and breaks `/ready`.
        """
        raw = self.database_url.strip()
        if raw.startswith(("postgresql+asyncpg://", "postgres+asyncpg://")):
            return self
        if raw.startswith("postgresql://"):
            self.database_url = "postgresql+asyncpg://" + raw.removeprefix("postgresql://")
        elif raw.startswith("postgres://"):
            self.database_url = "postgresql+asyncpg://" + raw.removeprefix("postgres://")
        return self


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton for FastAPI Depends() or workers."""
    return Settings()


def sync_database_url(url: str) -> str:
    """Convert an async SQLAlchemy URL to its sync form (used by the migration runner)."""
    return url.replace("+asyncpg", "").replace("+psycopg", "")


def database_hostname(url: str) -> str:
    """Hostname only — safe to log (no credentials). Used at API startup."""
    from urllib.parse import urlparse

    normalized = url.replace("postgresql+asyncpg://", "postgresql://").replace(
        "postgres://", "postgresql://"
    )
    parsed = urlparse(normalized)
    return parsed.hostname or "(missing-host)"


def resolve_repo_relative_path(path: str | None) -> str | None:
    """Resolve a path relative to repo root (where ``.env`` lives), not ``os.getcwd()``."""
    if path is None or not str(path).strip():
        return None
    p = Path(str(path).strip()).expanduser()
    if p.is_absolute():
        return str(p.resolve())
    return str((_REPO_ROOT / p).resolve())
