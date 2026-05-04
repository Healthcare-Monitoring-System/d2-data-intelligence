"""
FastAPI application factory.

TODO (D4):
  - Replace wildcard CORS with specific D3 origins in production.
  - Add OAuth2 bearer validation middleware (Keycloak JWKS).
"""

from __future__ import annotations

import logging
import socket
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.requests import Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import OperationalError
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware

from d2.api.deps import get_current_user
from d2.api.routes import health, vitals, vitals_routes, patients, alerts, devices, reports, auth
from d2.config import database_hostname, get_settings
from d2.db.connection import dispose_engine

log = logging.getLogger(__name__)

_DB_UNREACHABLE_BODY: dict[str, str] = {
    "detail": (
        "Cannot connect to the database. Check DATABASE_URL (host, port, SSL), "
        "network, VPN, and DNS. An empty patients table would return HTTP 200 with []."
    )
}


@asynccontextmanager
async def _lifespan(app: FastAPI):
    """Log which DB the process uses; release engine on shutdown."""
    settings = get_settings()
    log.info(
        "API using database host=%s pg_ssl_required=%s env_file=repo-root .env",
        database_hostname(settings.database_url),
        settings.pg_ssl_required,
    )
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    
    app = FastAPI(
        title="D2 Intelligence API",
        description="Data & Intelligence layer — vitals scoring, history, alerts integration.",
        version="0.1.0",
        lifespan=_lifespan,
    )

    # Configure SessionMiddleware for secure session_id cookie
    # (tokens are stored server-side in memory, not in the cookie)
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret_key,
        https_only=False,  # Set True in production (HTTPS required)
        same_site="lax",
        max_age=600,  # 10 minutes (matches OIDC flow timeout)
    )

    # Configure CORS origins from settings.
    allow_origins = [o.strip() for o in settings.cors_allow_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        """Prometheus scrape endpoint."""
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    def _db_unreachable_response(
        _request: Request, label: str, exc: BaseException
    ) -> JSONResponse:
        log.warning("Database connection failed (%s): %s", label, exc)
        return JSONResponse(status_code=503, content=_DB_UNREACHABLE_BODY)

    @app.exception_handler(OperationalError)
    async def _db_sa_error(request: Request, exc: OperationalError) -> JSONResponse:
        """SQLAlchemy-wrapped connect / pool checkout failures."""
        return _db_unreachable_response(request, "operational", exc)

    @app.exception_handler(socket.gaierror)
    async def _db_dns_error(request: Request, exc: socket.gaierror) -> JSONResponse:
        """asyncpg often surfaces DNS failures as raw ``socket.gaierror`` (not OperationalError)."""
        return _db_unreachable_response(request, "dns", exc)

    @app.exception_handler(ConnectionRefusedError)
    async def _db_refused(request: Request, exc: ConnectionRefusedError) -> JSONResponse:
        """Nothing listening on host:port (wrong port, DB down, firewall)."""
        return _db_unreachable_response(request, "refused", exc)

    app.include_router(health.router, tags=["health"])
    auth_dependency = [Depends(get_current_user)]
    app.include_router(vitals.router, prefix="/v1", tags=["vitals"], dependencies=auth_dependency)
    app.include_router(vitals_routes.router, prefix="/api", tags=["vitals"], dependencies=auth_dependency)
    app.include_router(patients.router, prefix="/api", tags=["patients"], dependencies=auth_dependency)
    app.include_router(alerts.router, prefix="/api", tags=["alerts"], dependencies=auth_dependency)
    app.include_router(devices.router, prefix="/api", tags=["devices"], dependencies=auth_dependency)
    app.include_router(reports.router, prefix="/api", tags=["reports"], dependencies=auth_dependency)
    app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
    return app


app = create_app()
