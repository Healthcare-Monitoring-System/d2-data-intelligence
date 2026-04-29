"""Report data endpoints."""

from datetime import datetime
from fastapi import APIRouter, HTTPException, Query
from typing import Optional

from d2.api.schemas import ReportData, VitalsReport, VitalStatistics, VitalDataPoint, ReportPeriod
from d2.api.routes.patients import MOCK_PATIENTS
from d2.api.routes.vitals_routes import MOCK_VITALS
from d2.api.routes.alerts import MOCK_ALERTS
from d2.api.routes.devices import MOCK_DEVICES, PATIENT_DEVICES


router = APIRouter()


@router.get("/patients/{patient_id}/report-data", response_model=ReportData, tags=["reports"])
def get_report_data(
    patient_id: str,
    from_date: str = Query(..., alias="from", description="Start date (YYYY-MM-DD)"),
    to_date: str = Query(..., alias="to", description="End date (YYYY-MM-DD)"),
) -> ReportData:
    """Get aggregated report data for a patient in a date range.

    Returns patient info, vitals statistics, alerts, and devices for
    the specified period. Useful for PDF report generation.

    Args:
        patient_id: Patient ID (e.g. "P001")
        from_date: Start date (YYYY-MM-DD format)
        to_date: End date (YYYY-MM-DD format)

    Returns:
        ReportData with aggregated statistics and alerts

    Raises:
        HTTPException: 404 if patient not found
    """
    # Find patient
    patient = None
    for p in MOCK_PATIENTS:
        if p.id == patient_id:
            patient = p
            break

    if patient is None:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")

    # Parse dates
    try:
        from_ts = int(datetime.strptime(from_date, "%Y-%m-%d").timestamp() * 1000)
        to_ts = int(datetime.strptime(to_date, "%Y-%m-%d").timestamp() * 1000)
        # Add 24 hours to to_date to include the entire day
        to_ts += 86400000
    except ValueError:
        raise HTTPException(
            status_code=400, detail="Dates must be in YYYY-MM-DD format"
        )

    # Filter vitals for patient and date range
    patient_vitals = MOCK_VITALS.get(patient_id, [])
    vitals_in_range = [
        v for v in patient_vitals
        if from_ts <= v.timestamp <= to_ts
    ]

    # Calculate statistics for each vital type
    def calculate_stats(vitals, field_name: str) -> VitalStatistics:
        """Calculate min/max/avg for a vital field."""
        if not vitals:
            return VitalStatistics(
                avg=0.0, min=0.0, max=0.0,
                data=[VitalDataPoint(timestamp=from_ts, value=0.0)]
            )

        values = []
        data_points = []

        for vital in vitals:
            value = getattr(vital, field_name)
            values.append(value)
            data_points.append(VitalDataPoint(
                timestamp=vital.timestamp,
                value=value
            ))

        return VitalStatistics(
            avg=sum(values) / len(values) if values else 0.0,
            min=min(values) if values else 0.0,
            max=max(values) if values else 0.0,
            data=data_points
        )

    # Build vitals report
    vitals_report = VitalsReport(
        pulse_rate=calculate_stats(vitals_in_range, "pulseRate"),
        spo2=calculate_stats(vitals_in_range, "spo2"),
        temperature=calculate_stats(vitals_in_range, "temperature"),
    )

    # Filter alerts for patient and date range
    patient_alerts = [
        a for a in MOCK_ALERTS
        if a.patientId == patient_id and from_ts <= a.timestamp <= to_ts
    ]

    # Get patient's devices
    device_ids = PATIENT_DEVICES.get(patient_id, [])
    patient_devices = [d for d in MOCK_DEVICES if d.id in device_ids]

    # Build report period
    period = ReportPeriod(
        from_date=from_date,
        to_date=to_date,
    )

    return ReportData(
        patient=patient,
        period=period,
        vitals=vitals_report,
        alerts=patient_alerts,
        devices=patient_devices,
    )
