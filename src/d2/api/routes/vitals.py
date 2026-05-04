"""
Vitals REST endpoints — primary contract for D3.

Time-series readings live in InfluxDB; Postgres holds model_predictions and
alert snapshots. These endpoints are read-only views over that output.
Keep response shapes aligned with ``docs/INTEGRATION_D3.md``.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from d2.api.deps import DbSession
from d2.api.converters import normalized_legacy_severity
from d2.api.schemas.vitals_v1 import V1VitalReading, V1LatestResponse, V1HistoryResponse
from d2.api.schemas import DashboardSummary, LegacyAlert
from d2.db import repository

router = APIRouter()


@router.get("/devices/{device_id}/latest", response_model=V1LatestResponse)
async def get_latest(device_id: str, session: DbSession) -> V1LatestResponse:
    row = await repository.get_latest_for_device(session, device_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"no readings for device {device_id!r}")
    return V1LatestResponse(reading=V1VitalReading.model_validate(row))


@router.get("/devices/{device_id}/history", response_model=V1HistoryResponse)
async def get_history(
    device_id: str,
    session: DbSession,
    minutes: int = Query(60, ge=1, le=10080),
    limit: int = Query(1000, ge=1, le=10000),
) -> V1HistoryResponse:
    rows = await repository.get_history(session, device_id, minutes=minutes, limit=limit)
    items = [V1VitalReading.model_validate(r) for r in rows]
    return V1HistoryResponse(items=items, count=len(items))


@router.get("/dashboard/summary", response_model=DashboardSummary)
async def get_dashboard_summary(
    session: DbSession,
    minutes: int = Query(15, ge=1, le=10080),
) -> DashboardSummary:
    counts = await repository.get_dashboard_summary(session, minutes=minutes)
    return DashboardSummary(window_minutes=minutes, **counts)


@router.get("/alerts", response_model=list[LegacyAlert])
async def get_alerts(
    session: DbSession,
    device_id: str | None = Query(None),
    limit: int = Query(50, ge=1, le=500),
) -> list[LegacyAlert]:
    rows = await repository.list_alerts(session, device_id=device_id, limit=limit)
    resolved: list[LegacyAlert] = []
    for r in rows:
        d = dict(r)
        # Remove columns not part of LegacyAlert (patient join extras).
        for k in ("patient_id", "patient_full_name"):
            d.pop(k, None)
        d["severity"] = normalized_legacy_severity(d.get("severity"))
        resolved.append(LegacyAlert.model_validate(d))
    return resolved
