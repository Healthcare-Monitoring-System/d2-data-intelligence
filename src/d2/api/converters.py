"""Map database rows to D3-facing Pydantic models."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from d2.api.id_utils import format_patient_slug
from d2.api.schemas.alert import LiveAlert
from d2.api.schemas.device import DeviceInfo
from d2.api.schemas.patient import Patient
from d2.api.schemas.vital import MotionData, VitalReading


def _age_from_dob(dob: date | None) -> int:
    if dob is None:
        return 0
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def patient_row_to_api(
    row: dict[str, Any],
    *,
    device_ids: list[str],
    doctor_id: str | None,
    doctor_name: str | None,
    status: str,
    last_updated_iso: str,
) -> Patient:
    """Build Patient from patients row + enrichment."""
    dob = row.get("date_of_birth")
    if isinstance(dob, datetime):
        dob = dob.date()
    notes = row.get("notes") or ""
    gender = (row.get("gender") or "other").lower()
    if gender not in {"male", "female", "other"}:
        gender = "other"

    # Use admitted_at when available; fall back to created_at for older rows.
    admitted = row.get("admitted_at") or row.get("created_at")
    if isinstance(admitted, datetime):
        admission_str = admitted.date().isoformat()
    elif admitted:
        admission_str = str(admitted)[:10]
    else:
        admission_str = date.today().isoformat()

    return Patient(
        id=format_patient_slug(int(row["id"])),
        name=row.get("full_name") or "Unknown",
        email=row.get("email") or "",
        age=_age_from_dob(dob if isinstance(dob, date) else None),
        gender=gender,
        condition="Remote monitoring",
        status=status,
        assignedDoctor=doctor_id,
        assignedDoctorName=doctor_name,
        admissionDate=admission_str,
        roomNumber=None,
        contactNumber=row.get("contact_number"),
        emergencyContact=None,
        devices=device_ids,
        lastUpdated=last_updated_iso,
    )


def row_to_live_alert(row: dict[str, Any]) -> LiveAlert:
    """Map alerts + optional patient columns to LiveAlert."""
    ts = row["ts"]
    if isinstance(ts, datetime):
        ms = int(ts.replace(tzinfo=ts.tzinfo or timezone.utc).timestamp() * 1000)
    else:
        ms = int(datetime.now(tz=timezone.utc).timestamp() * 1000)

    severity = normalize_live_severity(str(row.get("severity") or "info"))
    pname = row.get("patient_full_name") or ""
    if not pname or not pname.strip():
        pname = "Unknown patient"
    pid = row.get("patient_id")
    patient_slug = format_patient_slug(int(pid)) if pid is not None else ""

    return LiveAlert(
        id=str(row["id"]),
        patientId=patient_slug,
        patientName=str(pname).strip(),
        message=str(row.get("reason") or ""),
        severity=severity,
        timestamp=ms,
        acknowledged=bool(row.get("acknowledged")),
    )


def normalize_live_severity(sev: str) -> Any:
    s = sev.strip().lower()
    if s in ("critical", "warning", "info"):
        return s
    if s in ("normal", "unknown"):
        return "info"
    return "warning"


def device_row_to_api(
    *,
    device_id: str,
    label: str | None,
    hardware_model: str | None,
    firmware_version: str | None,
    last_seen: datetime | None,
    assigned_patient_pk: int | None,
    recent_ok: bool,
    battery_level: int | None = None,
    device_type: str | None = None,
    connection_status: str | None = None,
) -> DeviceInfo:
    """Device catalog + vitals-derived status.

    connection_status from DB is authoritative when present;
    falls back to recent_ok/last_seen heuristic for older rows.
    """
    if connection_status in ("connected", "disconnected"):
        conn_status = connection_status
    elif recent_ok:
        conn_status = "connected"
    else:
        conn_status = "disconnected"

    last_sync_iso: str | None = None
    if last_seen:
        ls = last_seen
        if ls.tzinfo is None:
            ls = ls.replace(tzinfo=timezone.utc)
        last_sync_iso = ls.isoformat().replace("+00:00", "Z")

    dtype = device_type or hardware_model or (label or "").lower()[:32] or "sensor"
    return DeviceInfo(
        id=device_id,
        type=dtype,
        name=label or device_id,
        status=conn_status,
        batteryLevel=battery_level,
        signalStrength=None,
        lastSync=last_sync_iso,
        assignedPatient=format_patient_slug(assigned_patient_pk)
        if assigned_patient_pk is not None
        else None,
        firmware=firmware_version,
    )


def vital_row_to_reading(row: dict[str, Any], *, patient_slug: str) -> VitalReading:
    ts = row["ts"]
    if isinstance(ts, datetime):
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        ms = int(ts.timestamp() * 1000)
    else:
        ms = int(datetime.now(tz=timezone.utc).timestamp() * 1000)

    overall = row.get("overall_status") or "normal"
    o = str(overall).lower()
    if o not in ("normal", "warning", "critical"):
        o = "normal"

    motion = MotionData(
        acc={"x": 0.0, "y": 0.0, "z": 0.0},
        gyro={"x": 0.0, "y": 0.0, "z": 0.0},
    )

    return VitalReading(
        patientId=patient_slug,
        deviceId=str(row["device_id"]) if row.get("device_id") else None,
        timestamp=ms,
        temperature=float(row["temperature"]) if row.get("temperature") is not None else 0.0,
        spo2=float(row["blood_oxygen"]) if row.get("blood_oxygen") is not None else 0.0,
        pulseRate=float(row["pulse"]) if row.get("pulse") is not None else 0.0,
        motionData=motion,
        status=o,
        trend="stable",
    )


def normalized_legacy_severity(raw: Any) -> str:
    """v1 LegacyAlert severity union."""
    s = str(raw or "info").lower()
    if s == "normal":
        return "info"
    if s in ("critical", "warning", "info"):
        return s
    return "info"

