"""
Vitals REST endpoints — primary contract for D3.

The worker writes to the same `vitals_readings` and `alerts` tables, so these
endpoints are read-only views over its output. Keep response shapes aligned
with `docs/INTEGRATION_D3.md`.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from d2.api.deps import DbSession
from d2.api.schemas import (
    Alert,
    DashboardSummary,
    DeviceInfo,
    HistoryResponse,
    LatestResponse,
    VitalReading,
)
from d2.db import repository

router = APIRouter()


@router.get("/devices", response_model=list[DeviceInfo])
async def list_devices(session: DbSession) -> list[DeviceInfo]:
    """List all known devices that have produced at least one reading.
    Used by downstream services (e.g. the model service) to discover devices."""
    rows = await repository.list_devices(session)
    return [DeviceInfo.model_validate(r) for r in rows]


@router.get("/devices/{device_id}/latest", response_model=LatestResponse)
async def get_latest(device_id: str, session: DbSession) -> LatestResponse:
    row = await repository.get_latest_for_device(session, device_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"no readings for device {device_id!r}")
    return LatestResponse(reading=VitalReading.model_validate(row))


@router.get("/devices/{device_id}/history", response_model=HistoryResponse)
async def get_history(
    device_id: str,
    session: DbSession,
    minutes: int = Query(60, ge=1, le=10080),
    limit: int = Query(1000, ge=1, le=10000),
) -> HistoryResponse:
    rows = await repository.get_history(session, device_id, minutes=minutes, limit=limit)
    items = [VitalReading.model_validate(r) for r in rows]
    return HistoryResponse(items=items, count=len(items))


@router.get("/dashboard/summary", response_model=DashboardSummary)
async def get_dashboard_summary(
    session: DbSession,
    minutes: int = Query(15, ge=1, le=10080),
) -> DashboardSummary:
    counts = await repository.get_dashboard_summary(session, minutes=minutes)
    return DashboardSummary(window_minutes=minutes, **counts)


@router.get("/alerts", response_model=list[Alert])
async def get_alerts(
    session: DbSession,
    device_id: str | None = Query(None),
    limit: int = Query(50, ge=1, le=500),
) -> list[Alert]:
    rows = await repository.list_alerts(session, device_id=device_id, limit=limit)
    return [Alert.model_validate(r) for r in rows]
