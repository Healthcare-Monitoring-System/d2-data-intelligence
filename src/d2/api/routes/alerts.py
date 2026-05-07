"""Alert management endpoints — backed by ``alerts`` table."""

from __future__ import annotations

import logging
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from d2.api.converters import row_to_live_alert
from d2.api.deps import DbSession, require_roles
from d2.api.schemas import AcknowledgeAlertResponse, LiveAlert
from d2.db import repository
from d2.observability.metrics import ALERTS_ACKNOWLEDGED

log = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "/alerts",
    response_model=list[LiveAlert],
    tags=["alerts"],
    dependencies=[Depends(require_roles("doctor", "admin", "patient"))],
)
async def get_alerts(
    session: DbSession,
    user: dict = Depends(require_roles("doctor", "admin", "patient")),
    patient_id: int | None = None,
    limit: int = 500
) -> list[LiveAlert]:
    """All alerts, newest first (see ``alerts`` + ``patients`` join)."""
    role = str(user.get("role") or "").lower()
    
    # If the user is a patient, they can only see their own alerts
    if "patient" in role:
        auth_subject_id = user.get("auth_subject_id")
        if not auth_subject_id:
            raise HTTPException(status_code=403, detail="Patient profile not linked")
        
        pid = await repository.fetch_patient_id_by_auth_subject(session, auth_subject_id)
        if not pid:
            raise HTTPException(status_code=403, detail="Patient profile not found")
        
        patient_id = pid
        
    rows = await repository.list_live_alerts(session, limit=limit, patient_id=patient_id)
    return [row_to_live_alert(dict(r)) for r in rows]


@router.patch(
    "/alerts/{alert_id}/acknowledge",
    response_model=AcknowledgeAlertResponse,
    tags=["alerts"],
    dependencies=[Depends(require_roles("doctor", "admin"))],
)
async def acknowledge_alert(alert_id: str, session: DbSession, user: dict = Depends(require_roles("doctor", "admin"))) -> AcknowledgeAlertResponse:
    try:
        aid = int(alert_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="alert id must be an integer database id"
        ) from exc

    chk = await session.execute(text("SELECT 1 FROM alerts WHERE id = :id"), {"id": aid})
    if chk.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail=f"Alert with id '{alert_id}' not found")

    await repository.acknowledge_alert(session, aid)
    ALERTS_ACKNOWLEDGED.inc()
    
    # Log acknowledgment
    username = user.get("preferred_username") or user.get("email") or "unknown_user"
    log.info(f"Alert {alert_id} acknowledged by user: {username} (auth_subject_id: {user.get('auth_subject_id')})")
    
    return AcknowledgeAlertResponse(
        success=True, message=f"Alert {alert_id} acknowledged successfully"
    )
