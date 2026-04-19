"""
Liveness/readiness endpoints for Kubernetes and load balancers.

TODO (Platform):
  - Readiness: check Postgres + Kafka connectivity when those dependencies are required to serve traffic.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """Basic liveness — returns 200 if process is up."""
    return {"status": "ok", "component": "d2-api"}


@router.get("/ready")
def ready() -> dict[str, str]:
    """
    TODO: verify DB and optional Kafka before marking ready.

    For early development returning ok is fine; tighten before production deploy.
    """
    return {"status": "ok", "component": "d2-api", "note": "dependency checks not implemented"}
