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
    """Vital reading from model_predictions (v1 API response shape).

    Raw time-series readings live in InfluxDB; this view is derived from
    model_predictions. Vitals columns (pulse, blood_oxygen, temperature) are
    returned as NULL — fetch from InfluxDB directly for the raw sensor values.
    """

    device_id: str = Field(..., description="Device ID")
    ts: datetime = Field(..., description="Timestamp of reading")
    pulse: Optional[int] = Field(None, description="Heart rate in BPM; null = no contact")
    blood_oxygen: Optional[float] = Field(None, description="SpO2 %; null = no contact")
    temperature: Optional[float] = Field(None, description="Temperature °C; null = probe off body")
    is_falling: bool = Field(False, description="Whether fall detected")
    is_moving: bool = Field(False, description="Whether user moving")
    contact_ok: bool = Field(False, description="Whether contact OK")
    hr_status: Optional[str] = Field(None, description="Heart rate status")
    spo2_status: Optional[str] = Field(None, description="SpO2 status")
    temp_status: Optional[str] = Field(None, description="Temperature status")
    overall_status: Optional[str] = Field(None, description="Overall health status")
    risk_score: Optional[float] = Field(None, description="MLP current risk score (0–1)")
    model_version: Optional[str] = Field(None, description="Model version used for scoring")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class V1LatestResponse(BaseModel):
    """Response containing latest reading."""

    reading: V1VitalReading


class V1HistoryResponse(BaseModel):
    """Response containing historical readings."""

    items: list[V1VitalReading]
    count: int
