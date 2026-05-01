"""
Liveness/readiness for K8s + load balancers.

`/ready` actually pings the DB so a misconfigured DATABASE_URL fails fast at
deploy time rather than at first traffic. We deliberately don't ping Kafka
here — readiness is scoped to the API's own dependencies.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from d2.api.deps import DbSession

router = APIRouter()
log = logging.getLogger(__name__)


class HealthBody(BaseModel):
    status: str = Field(..., examples=["ok"])
    component: str = Field(..., examples=["d2-api"])


class ReadyBody(BaseModel):
    """`/ready`: 200 when DB answers `SELECT 1`; 503 when connect fails."""

    status: str = Field(..., examples=["ok", "degraded"])
    component: str = Field(..., examples=["d2-api"])
    reason: str | None = Field(
        default=None,
        description='When DB is unreachable, `status` is "degraded" and this is e.g. "db_unreachable".',
        examples=["db_unreachable"],
    )


@router.get("/health", response_model=HealthBody)
def health() -> dict[str, str]:
    return {"status": "ok", "component": "d2-api"}


@router.get(
    "/ready",
    response_model=ReadyBody,
    responses={
        503: {
            "description": "Database unreachable (bad DATABASE_URL, DNS, network, VPN, or TLS).",
            "model": ReadyBody,
        },
    },
)
async def ready(session: DbSession, response: Response) -> dict[str, str]:
    try:
        result = await session.execute(text("SELECT 1"))
        result.scalar_one()
    except Exception as exc:
        log.warning("readiness DB check failed: %s", exc)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "degraded", "component": "d2-api", "reason": "db_unreachable"}
    return {"status": "ok", "component": "d2-api"}
