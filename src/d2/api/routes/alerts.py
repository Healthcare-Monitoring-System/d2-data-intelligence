"""Alert management endpoints — backed by ``alerts`` table."""

from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from d2.api.converters import row_to_live_alert
from d2.api.deps import DbSession
from d2.api.schemas import AcknowledgeAlertResponse, LiveAlert
from d2.db import repository
from d2.observability.metrics import ALERTS_ACKNOWLEDGED

log = logging.getLogger(__name__)
router = APIRouter()


@router.get("/alerts", response_model=list[LiveAlert], tags=["alerts"])
async def get_alerts(session: DbSession, limit: int = 500, patient_id: int | None = None) -> list[LiveAlert]:
    """All alerts, newest first (see ``alerts`` + ``patients`` join)."""
    rows = await repository.list_live_alerts(session, limit=limit, patient_id=patient_id)
    return [row_to_live_alert(dict(r)) for r in rows]


@router.patch("/alerts/{alert_id}/acknowledge", response_model=AcknowledgeAlertResponse, tags=["alerts"])
async def acknowledge_alert(alert_id: str, session: DbSession) -> AcknowledgeAlertResponse:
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
    log.info(f"Alert {alert_id} acknowledged")
    
    return AcknowledgeAlertResponse(
        success=True, message=f"Alert {alert_id} acknowledged successfully"
    )
