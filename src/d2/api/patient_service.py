"""Load + enrich Patient from database rows."""

from __future__ import annotations

from datetime import datetime, timezone

from d2.api.converters import patient_row_to_api
from d2.api.schemas.patient import Patient
from d2.db import repository


def doctor_slug(doctor_pk: int | None) -> str | None:
    if doctor_pk is None:
        return None
    return f"D{int(doctor_pk):03d}"


def iso_z(dt: datetime | None) -> str:
    if dt is None:
        ts = datetime.now(tz=timezone.utc)
    else:
        ts = dt
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        else:
            ts = ts.astimezone(timezone.utc)
    return ts.isoformat().replace("+00:00", "Z")


async def enrich_patient_row(session, row: dict) -> Patient:
    pid = int(row["id"])
    device_ids = await repository.fetch_current_devices_for_patient(session, pid)
    doc = await repository.fetch_primary_doctor(session, pid)
    dslug = doctor_slug(int(doc["doctor_id"])) if doc else None
    dname = str(doc["display_name"]) if doc and doc.get("display_name") else None
    status, latest_ts = await repository.fetch_latest_overall_from_devices(session, device_ids)
    lu = latest_ts if latest_ts else row.get("updated_at") or row.get("created_at")
    dt = lu if isinstance(lu, datetime) else None
    return patient_row_to_api(
        row,
        device_ids=device_ids,
        doctor_id=dslug,
        doctor_name=dname,
        status=status or "normal",
        last_updated_iso=iso_z(dt),
    )
