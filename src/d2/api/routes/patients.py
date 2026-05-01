"""Patient API routes — backed by Postgres (Supabase)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from d2.api.deps import DbSession
from d2.api.id_utils import parse_patient_slug
from d2.api.patient_service import enrich_patient_row
from d2.api.schemas.patient import Patient, PatientListResponse, PatientSummary
from d2.db import repository

router = APIRouter(tags=["patients"])
__all__ = ["router"]


@router.get("/patients", response_model=PatientListResponse)
async def get_patients(session: DbSession) -> PatientListResponse:
    """List patients from ``patients`` + assignments + latest vitals status."""
    rows = await repository.fetch_all_patients(session)
    enriched = [await enrich_patient_row(session, r) for r in rows]
    return PatientListResponse(patients=enriched)


@router.get("/patients/summary", response_model=PatientSummary)
async def get_patients_summary(session: DbSession) -> PatientSummary:
    body = await get_patients(session)
    pts = body.patients
    total = len(pts)
    critical = sum(1 for p in pts if p.status == "critical")
    warning = sum(1 for p in pts if p.status == "warning")
    normal = sum(1 for p in pts if p.status == "normal")
    return PatientSummary(total=total, critical=critical, warning=warning, normal=normal)


@router.get("/patients/{patient_id}", response_model=Patient)
async def get_patient(patient_id: str, session: DbSession) -> Patient:
    """One patient by ``P012`` slug or numeric id."""
    pk = parse_patient_slug(patient_id)
    row = await repository.fetch_patient_by_id(session, pk)
    if row is None:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")
    return await enrich_patient_row(session, row)
