"""Alert management endpoints."""

from typing import List
import uuid
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException

from d2.api.schemas import LiveAlert, AcknowledgeAlertResponse


router = APIRouter()

# Mock alerts database (in-memory)
MOCK_ALERTS = [
    LiveAlert(
        id=str(uuid.uuid4()),
        patientId="P003",
        patientName="Robert Johnson",
        message="Heart rate critically high: 135 bpm for patient Robert Johnson",
        severity="critical",
        timestamp=int((datetime.utcnow() - timedelta(minutes=2)).timestamp() * 1000),
        acknowledged=False,
    ),
    LiveAlert(
        id=str(uuid.uuid4()),
        patientId="P001",
        patientName="John Doe",
        message="SpO2 dropped below 92% for patient John Doe",
        severity="critical",
        timestamp=int((datetime.utcnow() - timedelta(minutes=8)).timestamp() * 1000),
        acknowledged=True,
    ),
    LiveAlert(
        id=str(uuid.uuid4()),
        patientId="P002",
        patientName="Mary Smith",
        message="Temperature elevated: 38.7°C for patient Mary Smith",
        severity="warning",
        timestamp=int((datetime.utcnow() - timedelta(minutes=15)).timestamp() * 1000),
        acknowledged=False,
    ),
    LiveAlert(
        id=str(uuid.uuid4()),
        patientId="P003",
        patientName="Robert Johnson",
        message="SpO2 below 94% for patient Robert Johnson",
        severity="warning",
        timestamp=int((datetime.utcnow() - timedelta(minutes=25)).timestamp() * 1000),
        acknowledged=False,
    ),
    LiveAlert(
        id=str(uuid.uuid4()),
        patientId="P001",
        patientName="John Doe",
        message="Vital signs returned to normal for patient John Doe",
        severity="info",
        timestamp=int((datetime.utcnow() - timedelta(minutes=45)).timestamp() * 1000),
        acknowledged=True,
    ),
    LiveAlert(
        id=str(uuid.uuid4()),
        patientId="P002",
        patientName="Mary Smith",
        message="Device sync completed successfully for patient Mary Smith",
        severity="info",
        timestamp=int((datetime.utcnow() - timedelta(minutes=60)).timestamp() * 1000),
        acknowledged=False,
    ),
]


@router.get("/alerts", response_model=List[LiveAlert], tags=["alerts"])
def get_alerts() -> List[LiveAlert]:
    """Get all alerts sorted by timestamp (newest first).

    Returns list of all stored alerts, ordered by most recent first.
    Includes both acknowledged and unacknowledged alerts.
    """
    # Sort by timestamp descending (newest first)
    sorted_alerts = sorted(MOCK_ALERTS, key=lambda a: a.timestamp, reverse=True)
    return sorted_alerts


@router.patch("/alerts/{alert_id}/acknowledge", response_model=AcknowledgeAlertResponse, tags=["alerts"])
def acknowledge_alert(alert_id: str) -> AcknowledgeAlertResponse:
    """Mark an alert as acknowledged.

    Args:
        alert_id: UUID of the alert to acknowledge

    Returns:
        Success response with message

    Raises:
        HTTPException: 404 if alert not found
    """
    # Find the alert by id
    alert = None
    for i, a in enumerate(MOCK_ALERTS):
        if a.id == alert_id:
            alert = a
            alert_index = i
            break

    if alert is None:
        raise HTTPException(status_code=404, detail=f"Alert with id '{alert_id}' not found")

    # Mark as acknowledged
    MOCK_ALERTS[alert_index].acknowledged = True

    return AcknowledgeAlertResponse(
        success=True, message=f"Alert {alert_id} acknowledged successfully"
    )
