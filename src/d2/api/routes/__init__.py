"""FastAPI routers — one file per resource area for cleaner PRs from parallel branches."""

from . import health, vitals, patients

__all__ = ["health", "vitals", "patients"]

