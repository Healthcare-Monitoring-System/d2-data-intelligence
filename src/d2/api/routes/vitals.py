"""
Vitals ingestion and scoring REST endpoints — primary contract for D3.

TODO (API track):
  1) POST /v1/vitals/ingest — accept D1-shaped payload; validate; optionally push to Kafka for async path.
  2) GET /v1/patients/{id}/latest — return enriched VitalReading + scores.
  3) GET /v1/patients/{id}/history — paginated time series for charts.
  4) GET /v1/doctors/{id}/summary — PatientSummary counts for dashboard cards.

Request/response models should mirror docs/INTEGRATION_D3.md (Pydantic models in d2.api.schemas).

TODO (Auth): depend on a get_current_user / verify_token dependency from d2.api.deps once Keycloak is wired.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.post("/vitals/score")
async def score_vitals_placeholder() -> dict[str, str]:
    """
    Placeholder — replace with real body model and call into d2.features + d2.models.inference + d2.db.

    Returns 501 until implemented so clients fail explicitly during integration.
    """
    raise HTTPException(
        status_code=501,
        detail="Implement score endpoint: wire features, model inference, and persistence.",
    )
