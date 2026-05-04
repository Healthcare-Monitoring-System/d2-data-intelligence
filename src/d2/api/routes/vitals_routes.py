"""Vitals API routes for D3 (`/api/patients/...`) — latest risk from ``model_predictions``."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query

from d2.api.converters import vital_row_to_reading
from d2.api.deps import DbSession
from d2.api.id_utils import format_patient_slug, parse_patient_slug
from d2.api.schemas.vital import VitalReading
from d2.db import repository

router = APIRouter(tags=["vitals"])


@router.get("/patients/{patient_id}/vitals", response_model=VitalReading)
async def get_latest_vital(patient_id: str, session: DbSession) -> VitalReading:
    """Latest reading for patient (by ``patient_id`` on row or device assignment)."""
    pk = parse_patient_slug(patient_id)
    prow = await repository.fetch_patient_by_id(session, pk)
    if prow is None:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")

    rows = await repository.fetch_vitals_for_patient_range(
        session, pk, since=None, until=None, limit=1
    )
    if not rows:
        raise HTTPException(status_code=404, detail=f"No vitals found for patient {patient_id}")
    slug = format_patient_slug(pk)
    return vital_row_to_reading(rows[0], patient_slug=slug)


@router.get("/patients/{patient_id}/vitals/history", response_model=list[VitalReading])
async def get_vitals_history(
    patient_id: str,
    session: DbSession,
    hours: int = Query(24, ge=1, le=720, description="Hours of history (1–720)"),
) -> list[VitalReading]:
    """Historical vitals, newest first."""
    pk = parse_patient_slug(patient_id)
    prow = await repository.fetch_patient_by_id(session, pk)
    if prow is None:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")

    cutoff = datetime.now(tz=timezone.utc) - timedelta(hours=hours)
    rows = await repository.fetch_vitals_for_patient_range(
        session, pk, since=cutoff, until=None, limit=5000
    )
    if not rows:
        raise HTTPException(
            status_code=404,
            detail=f"No vitals found for patient {patient_id} in the last {hours} hours",
        )
    slug = format_patient_slug(pk)
    return [vital_row_to_reading(r, patient_slug=slug) for r in rows]
