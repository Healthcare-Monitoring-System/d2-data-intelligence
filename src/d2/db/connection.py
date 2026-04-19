"""
Database engine/session factory.

TODO (DB track):
  1) Use SQLAlchemy 2.0 async engine from Settings.database_url.
  2) Provide get_session() async context manager for FastAPI routes and workers.
  3) Pool sizing for K8s: tune via env vars.

TODO (Tests):
  - Use pytest with Docker Compose or testcontainers for integration tests.
"""

from __future__ import annotations

from typing import Any


def get_engine() -> Any:
    """Return SQLAlchemy AsyncEngine after implementation."""
    raise NotImplementedError("Implement get_engine in d2.db.connection")
