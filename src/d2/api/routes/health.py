"""
Liveness/readiness for K8s + load balancers.

`/ready` actually pings the DB so a misconfigured DATABASE_URL fails fast at
deploy time rather than at first traffic. We deliberately don't ping Kafka
here — readiness is scoped to the API's own dependencies.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Response, status
from sqlalchemy import text

from d2.api.deps import DbSession

router = APIRouter()
log = logging.getLogger(__name__)


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "component": "d2-api"}


@router.get("/ready")
async def ready(session: DbSession, response: Response) -> dict[str, str]:
    try:
        result = await session.execute(text("SELECT 1"))
        result.scalar_one()
    except Exception as exc:
        log.warning("readiness DB check failed: %s", exc)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "degraded", "component": "d2-api", "reason": "db_unreachable"}
    return {"status": "ok", "component": "d2-api"}
