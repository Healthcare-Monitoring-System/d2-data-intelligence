"""
Pydantic request/response models — kept in lock-step with `docs/INTEGRATION_D3.md`.

Field naming: snake_case across the wire (D3 maps to its own camelCase if needed).
Adding/removing a field here means editing INTEGRATION_D3.md in the same PR.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


Status = Literal["normal", "warning", "critical"]


class HealthResponse(BaseModel):
    status: str
    component: str | None = None
    note: str | None = None


class VitalReading(BaseModel):
    device_id: str
    ts: datetime
    pulse: int | None = None
    blood_oxygen: float | None = None
    temperature: float | None = None
    is_falling: bool = False
    is_moving: bool = False
    contact_ok: bool
    hr_status: Status | None = None
    spo2_status: Status | None = None
    temp_status: Status | None = None
    overall_status: Status | None = None
    risk_score: float | None = None
    model_version: str | None = None


class LatestResponse(BaseModel):
    reading: VitalReading


class HistoryResponse(BaseModel):
    items: list[VitalReading]
    count: int


class DashboardSummary(BaseModel):
    normal: int = 0
    warning: int = 0
    critical: int = 0
    unknown: int = 0
    window_minutes: int = Field(15, ge=1, le=10080)


class DeviceInfo(BaseModel):
    device_id: str
    last_seen: datetime
    reading_count: int


class Alert(BaseModel):
    id: int
    device_id: str
    ts: datetime
    severity: Status
    reason: str
    payload: dict[str, Any]
    acknowledged: bool = False
