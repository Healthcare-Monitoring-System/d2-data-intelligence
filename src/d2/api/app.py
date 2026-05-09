"""
FastAPI application factory.

TODO (D4):
  - Replace wildcard CORS with specific D3 origins in production.
  - Add OAuth2 bearer validation middleware (Keycloak JWKS).
"""

from __future__ import annotations

import logging
import socket
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.requests import Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import OperationalError

from d2.api.routes import health, vitals, vitals_routes, patients, alerts, devices, reports
from d2.config import database_hostname, get_settings
from d2.db.connection import dispose_engine
from d2.observability.metrics import API_ERRORS_TOTAL, API_REQUESTS_TOTAL, API_RESPONSE_SECONDS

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
    app = FastAPI(
        title="D2 Intelligence API",
        description="Data & Intelligence layer — vitals scoring, history, alerts integration.",
        version="0.1.0",
        lifespan=_lifespan,
    )

    # CORS — allow all origins for dev / demo; restrict to D3 origin in production.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def _metrics_middleware(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            path = _route_path(request)
            API_REQUESTS_TOTAL.labels(method=request.method, path=path).inc()
            API_RESPONSE_SECONDS.labels(method=request.method, path=path).observe(
                time.perf_counter() - start
            )
            if status_code >= 500:
                API_ERRORS_TOTAL.labels(
                    method=request.method,
                    path=path,
                    status=str(status_code),
                ).inc()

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
    app.include_router(vitals.router, prefix="/v1", tags=["vitals"])
    app.include_router(vitals_routes.router, prefix="/api", tags=["vitals"])
    app.include_router(patients.router, prefix="/api", tags=["patients"])
    app.include_router(alerts.router, prefix="/api", tags=["alerts"])
    app.include_router(devices.router, prefix="/api", tags=["devices"])
    app.include_router(reports.router, prefix="/api", tags=["reports"])
    return app


app = create_app()


def _route_path(request: Request) -> str:
    route = request.scope.get("route")
    if route and getattr(route, "path", None):
        return route.path
    return request.url.path
