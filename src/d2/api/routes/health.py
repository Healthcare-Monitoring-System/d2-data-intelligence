"""
Liveness/readiness/health for K8s + load balancers.

`/live` only proves the API process is alive. It should not check external
dependencies, because Kubernetes liveness failures restart the container.
`/ready` actually pings the DB so a misconfigured DATABASE_URL fails fast at
deploy time rather than at first traffic. We deliberately don't ping Kafka
there — readiness is scoped to the API's own dependencies.
`/health` is a fuller dependency health endpoint for humans/monitoring.
"""

from __future__ import annotations

import asyncio
import logging
import socket
from typing import Iterable

import httpx
from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import text

from d2.api.deps import DbSession
from d2.config import get_settings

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
async def health(session: DbSession, response: Response) -> dict[str, str]:
    settings = get_settings()
    checks_ok = True

    if not await _check_db(session):
        checks_ok = False

    if settings.keycloak_well_known_url:
        if not await _check_keycloak(settings.keycloak_well_known_url):
            checks_ok = False

    if not await _check_kafka(settings.kafka_bootstrap_servers):
        checks_ok = False

    if not checks_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "error", "component": "d2-api"}

    return {"status": "ok", "component": "d2-api"}


@router.get("/live", response_model=HealthBody)
async def live() -> dict[str, str]:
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


async def _check_db(session: DbSession) -> bool:
    try:
        result = await session.execute(text("SELECT 1"))
        result.scalar_one()
        return True
    except Exception as exc:
        log.warning("health DB check failed: %s", exc)
        return False


async def _check_keycloak(url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(url)
        if resp.status_code >= 400:
            log.warning("health Keycloak check failed: status=%s", resp.status_code)
            return False
        return True
    except Exception as exc:
        log.warning("health Keycloak check failed: %s", exc)
        return False


def _check_kafka_connection(host: str, port: int) -> None:
    with socket.create_connection((host, port), 2):
        pass


async def _check_kafka(bootstrap_servers: str) -> bool:
    host, port = _first_bootstrap(bootstrap_servers)
    if host is None or port is None:
        return False
    try:
        await asyncio.to_thread(_check_kafka_connection, host, port)
        return True
    except OSError as exc:
        log.warning("health Kafka check failed: %s", exc)
        return False


def _first_bootstrap(bootstrap_servers: str) -> tuple[str | None, int | None]:
    if not bootstrap_servers:
        return None, None
    servers: Iterable[str] = [s.strip() for s in bootstrap_servers.split(",") if s.strip()]
    if not servers:
        return None, None
    host_port = servers[0]
    if ":" not in host_port:
        return host_port, 9092
    host, port_raw = host_port.split(":", 1)
    try:
        return host, int(port_raw)
    except ValueError:
        return host, 9092
