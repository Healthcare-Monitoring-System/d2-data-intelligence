"""Device management endpoints — Postgres + vitals-derived activity."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException

from d2.api.converters import device_row_to_api
from d2.api.deps import DbSession
from d2.api.id_utils import parse_patient_slug
from d2.api.schemas import DeviceInfo
from d2.db import repository

router = APIRouter()


@router.get("/devices", response_model=list[DeviceInfo], tags=["devices"])
async def get_devices(session: DbSession) -> list[DeviceInfo]:
    """Registered ``devices`` rows plus any ``device_id`` seen only in vitals."""
    catalog = await repository.list_device_catalog(session)
    seen = {str(r["device_id"]) for r in catalog}
    extras = [did for did in await repository.list_device_ids_from_vitals(session) if did not in seen]
    rows = list(catalog)
    for did in extras:
        rows.append({"device_id": did, "label": None, "hardware_model": None, "firmware_version": None})

    out: list[DeviceInfo] = []
    stale_after = timedelta(minutes=15)
    now = datetime.now(tz=timezone.utc)

    for r in rows:
        did = str(r["device_id"])
        last_seen = await repository.fetch_device_last_seen(session, did)
        if last_seen and last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)

        assigned_pk = await repository.fetch_assigned_patient_for_device(session, did)
        recent_ok = False
        if last_seen:
            recent_ok = (now - last_seen) <= stale_after

        out.append(
            device_row_to_api(
                device_id=did,
                label=r.get("label"),
                hardware_model=r.get("hardware_model"),
                firmware_version=r.get("firmware_version"),
                last_seen=last_seen,
                assigned_patient_pk=assigned_pk,
                recent_ok=recent_ok,
                battery_level=r.get("battery_level"),
                device_type=r.get("device_type"),
                connection_status=r.get("connection_status"),
            )
        )
    return out


@router.get("/patients/{patient_id}/devices", response_model=list[DeviceInfo], tags=["devices"])
async def get_patient_devices(patient_id: str, session: DbSession) -> list[DeviceInfo]:
    """Devices currently assigned via ``patient_device_assignments`` (valid_to IS NULL)."""
    pk = parse_patient_slug(patient_id)
    ids = await repository.fetch_current_devices_for_patient(session, pk)
    if not ids:
        raise HTTPException(
            status_code=404,
            detail=f"No devices registered for patient {patient_id}",
        )

    stale_after = timedelta(minutes=15)
    now = datetime.now(tz=timezone.utc)
    cats = await repository.list_device_catalog(session)
    cat_map = {str(c["device_id"]): c for c in cats}
    out: list[DeviceInfo] = []

    for did in ids:
        row_catalog = cat_map.get(did)
        last_seen = await repository.fetch_device_last_seen(session, did)
        if last_seen and last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        recent_ok = False
        if last_seen:
            recent_ok = (now - last_seen) <= stale_after

        label = row_catalog.get("label") if row_catalog else None
        hw = row_catalog.get("hardware_model") if row_catalog else None
        fw = row_catalog.get("firmware_version") if row_catalog else None

        out.append(
            device_row_to_api(
                device_id=did,
                label=label,
                hardware_model=hw,
                firmware_version=fw,
                last_seen=last_seen,
                assigned_patient_pk=pk,
                recent_ok=recent_ok,
                battery_level=row_catalog.get("battery_level") if row_catalog else None,
                device_type=row_catalog.get("device_type") if row_catalog else None,
                connection_status=row_catalog.get("connection_status") if row_catalog else None,
            )
        )
    return out
