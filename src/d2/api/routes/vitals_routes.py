"""Vitals API routes."""

from datetime import datetime, timedelta
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from d2.api.schemas.vital import VitalReading, MotionData

router = APIRouter(tags=["vitals"])


# Mock vital readings data - with multiple readings per patient for history
MOCK_VITALS = {
    "P001": [
        VitalReading(
            patientId="P001",
            deviceId="DEV001",
            timestamp=int((datetime.utcnow() - timedelta(minutes=0)).timestamp() * 1000),
            temperature=37.2,
            spo2=96.5,
            pulseRate=72,
            motionData=MotionData(
                acc={"x": 0.05, "y": -0.12, "z": 9.81},
                gyro={"x": 0.002, "y": 0.001, "z": 0.003}
            ),
            status="normal",
            trend="stable"
        ),
        VitalReading(
            patientId="P001",
            deviceId="DEV001",
            timestamp=int((datetime.utcnow() - timedelta(minutes=5)).timestamp() * 1000),
            temperature=37.1,
            spo2=96.3,
            pulseRate=70,
            motionData=MotionData(
                acc={"x": 0.03, "y": -0.10, "z": 9.82},
                gyro={"x": 0.001, "y": 0.002, "z": 0.002}
            ),
            status="normal",
            trend="stable"
        ),
        VitalReading(
            patientId="P001",
            deviceId="DEV002",
            timestamp=int((datetime.utcnow() - timedelta(minutes=10)).timestamp() * 1000),
            temperature=37.0,
            spo2=96.0,
            pulseRate=68,
            motionData=MotionData(
                acc={"x": 0.02, "y": -0.08, "z": 9.80},
                gyro={"x": 0.000, "y": 0.001, "z": 0.001}
            ),
            status="normal",
            trend="stable"
        ),
        VitalReading(
            patientId="P001",
            deviceId="DEV002",
            timestamp=int((datetime.utcnow() - timedelta(hours=1)).timestamp() * 1000),
            temperature=36.9,
            spo2=95.8,
            pulseRate=65,
            motionData=MotionData(
                acc={"x": 0.01, "y": -0.05, "z": 9.79},
                gyro={"x": 0.0, "y": 0.0, "z": 0.001}
            ),
            status="warning",
            trend="down"
        ),
    ],
    "P002": [
        VitalReading(
            patientId="P002",
            deviceId="DEV003",
            timestamp=int((datetime.utcnow() - timedelta(minutes=2)).timestamp() * 1000),
            temperature=37.5,
            spo2=98.2,
            pulseRate=58,
            motionData=MotionData(
                acc={"x": 0.01, "y": -0.02, "z": 9.81},
                gyro={"x": 0.0, "y": 0.0, "z": 0.0}
            ),
            status="normal",
            trend="stable"
        ),
        VitalReading(
            patientId="P002",
            deviceId="DEV003",
            timestamp=int((datetime.utcnow() - timedelta(minutes=7)).timestamp() * 1000),
            temperature=37.4,
            spo2=98.0,
            pulseRate=56,
            motionData=MotionData(
                acc={"x": 0.01, "y": -0.01, "z": 9.81},
                gyro={"x": 0.0, "y": 0.0, "z": 0.0}
            ),
            status="normal",
            trend="stable"
        ),
    ],
    "P003": [
        VitalReading(
            patientId="P003",
            deviceId="DEV004",
            timestamp=int((datetime.utcnow() - timedelta(minutes=1)).timestamp() * 1000),
            temperature=38.9,
            spo2=89.5,
            pulseRate=128,
            motionData=MotionData(
                acc={"x": 0.15, "y": -0.25, "z": 9.75},
                gyro={"x": 0.008, "y": 0.012, "z": 0.010}
            ),
            status="critical",
            trend="up"
        ),
        VitalReading(
            patientId="P003",
            deviceId="DEV004",
            timestamp=int((datetime.utcnow() - timedelta(minutes=6)).timestamp() * 1000),
            temperature=38.5,
            spo2=91.0,
            pulseRate=115,
            motionData=MotionData(
                acc={"x": 0.12, "y": -0.20, "z": 9.76},
                gyro={"x": 0.006, "y": 0.010, "z": 0.008}
            ),
            status="warning",
            trend="up"
        ),
        VitalReading(
            patientId="P003",
            deviceId="DEV005",
            timestamp=int((datetime.utcnow() - timedelta(minutes=12)).timestamp() * 1000),
            temperature=38.0,
            spo2=93.0,
            pulseRate=105,
            motionData=MotionData(
                acc={"x": 0.08, "y": -0.15, "z": 9.78},
                gyro={"x": 0.004, "y": 0.007, "z": 0.005}
            ),
            status="warning",
            trend="stable"
        ),
    ],
}


@router.get("/patients/{patient_id}/vitals", response_model=VitalReading)
async def get_latest_vital(patient_id: str) -> VitalReading:
    """
    Get the latest vital reading for a patient.

    Args:
        patient_id: The patient ID (e.g., 'P001')

    Returns:
        VitalReading: The latest vital reading.

    Raises:
        HTTPException: 404 if patient has no vitals.
    """
    if patient_id not in MOCK_VITALS or not MOCK_VITALS[patient_id]:
        raise HTTPException(status_code=404, detail=f"No vitals found for patient {patient_id}")

    # Return the most recent vital (first in list, assuming sorted by timestamp descending)
    return MOCK_VITALS[patient_id][0]


@router.get("/patients/{patient_id}/vitals/history", response_model=list[VitalReading])
async def get_vitals_history(
    patient_id: str,
    hours: int = Query(24, ge=1, le=720, description="Hours of history to retrieve (1-720)")
) -> list[VitalReading]:
    """
    Get historical vital readings for a patient.

    Args:
        patient_id: The patient ID (e.g., 'P001')
        hours: Number of hours of history to retrieve (default: 24, max: 720/30 days)

    Returns:
        list[VitalReading]: List of vital readings sorted by timestamp (newest first).

    Raises:
        HTTPException: 404 if patient has no vitals.
    """
    if patient_id not in MOCK_VITALS or not MOCK_VITALS[patient_id]:
        raise HTTPException(status_code=404, detail=f"No vitals found for patient {patient_id}")

    cutoff_time = datetime.utcnow() - timedelta(hours=hours)
    cutoff_timestamp = int(cutoff_time.timestamp() * 1000)

    # Filter vitals within the time window
    filtered_vitals = [
        v for v in MOCK_VITALS[patient_id]
        if v.timestamp >= cutoff_timestamp
    ]

    if not filtered_vitals:
        raise HTTPException(
            status_code=404,
            detail=f"No vitals found for patient {patient_id} in the last {hours} hours"
        )

    return filtered_vitals
