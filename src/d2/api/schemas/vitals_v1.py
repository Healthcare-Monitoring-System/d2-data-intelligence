"""V1 API schemas for vitals endpoints (database representation)."""

from __future__ import annotations

from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class MotionDataV1(BaseModel):
    """Motion data for V1 vitals."""

    is_falling: bool = Field(..., description="Whether device detected fall")
    is_moving: bool = Field(..., description="Whether user is moving")
    contact_ok: bool = Field(..., description="Whether contact is good")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class V1VitalReading(BaseModel):
    """Vital reading from database (v1 API response shape).

    This matches the vitals_readings table schema, not the D3 integration format.
    """

    device_id: str = Field(..., description="Device ID")
    ts: datetime = Field(..., description="Timestamp of reading")
    pulse: int = Field(..., description="Heart rate in BPM")
    blood_oxygen: float = Field(..., description="SpO2 percentage")
    temperature: float = Field(..., description="Temperature in Celsius")
    is_falling: bool = Field(..., description="Whether fall detected")
    is_moving: bool = Field(..., description="Whether user moving")
    contact_ok: bool = Field(..., description="Whether contact OK")
    hr_status: str = Field(..., description="Heart rate status")
    spo2_status: str = Field(..., description="SpO2 status")
    temp_status: str = Field(..., description="Temperature status")
    overall_status: str = Field(..., description="Overall health status")
    risk_score: Optional[float] = Field(None, description="Risk score")
    model_version: str = Field(..., description="Model version used")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class V1LatestResponse(BaseModel):
    """Response containing latest reading."""

    reading: V1VitalReading


class V1HistoryResponse(BaseModel):
    """Response containing historical readings."""

    items: list[V1VitalReading]
    count: int
