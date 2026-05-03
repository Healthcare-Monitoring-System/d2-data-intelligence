"""
FastAPI application factory.

TODO (API track + D4):
  - Add OAuth2 bearer validation middleware (Keycloak JWKS).
  - Add CORS only for known D3 origins in non-local environments.

TODO (API track):
  - Register routers from d2.api.routes; implement OpenAPI examples matching docs/INTEGRATION_D3.md.
"""

from __future__ import annotations

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from d2.api.routes import health, vitals, vitals_routes, patients, alerts, devices, reports


def create_app() -> FastAPI:
    app = FastAPI(
        title="D2 Intelligence API",
        description="Data & Intelligence layer — vitals scoring, history, alerts integration.",
        version="0.1.0",
    )
    app.include_router(health.router, tags=["health"])
    app.include_router(vitals.router, prefix="/v1", tags=["vitals"])
    app.include_router(vitals_routes.router, prefix="/api", tags=["vitals"])
    app.include_router(patients.router, prefix="/api", tags=["patients"])
    app.include_router(alerts.router, prefix="/api", tags=["alerts"])
    app.include_router(devices.router, prefix="/api", tags=["devices"])
    app.include_router(reports.router, prefix="/api", tags=["reports"])

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        """Prometheus scrape endpoint for the API process."""
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
