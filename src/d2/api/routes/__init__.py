"""FastAPI routers — one file per resource area for cleaner PRs from parallel branches."""

from . import health, vitals, vitals_routes, patients, alerts, devices, reports, auth

__all__ = ["health", "vitals", "vitals_routes", "patients", "alerts", "devices", "reports", "auth"]

