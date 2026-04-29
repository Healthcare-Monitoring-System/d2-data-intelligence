"""Vital reading schemas matching D3 expectations."""

from typing import Optional, Literal
from pydantic import BaseModel, Field, ConfigDict


class MotionData(BaseModel):
    """Motion sensor data from D1 devices."""

    acc: dict = Field(..., description="Accelerometer (x, y, z in m/s²)")
    gyro: dict = Field(..., description="Gyroscope (x, y, z in rad/s)")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class D1VitalData(BaseModel):
    """Raw vital reading format coming from D1 devices."""

    timestamp: int = Field(..., description="Unix epoch ms")
    temperature: float = Field(..., description="°C (expected range: 35.0–40.0)")
    spo2: float = Field(..., description="% (expected range: 85–100)")
    pulseRate: float = Field(
        ...,
        validation_alias="pulse_rate",
        serialization_alias="pulse_rate",
        description="bpm (expected range: 40–180)"
    )
    motionData: MotionData = Field(
        ...,
        validation_alias="motion_data",
        serialization_alias="motion_data",
        description="Motion sensor readings"
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class VitalReadingBase(D1VitalData):
    """Base vital reading with D1 data."""

    pass


class VitalReading(VitalReadingBase):
    """Enriched vital reading as sent to D3.

    Extends D1VitalData with patient association, status classification,
    and trend analysis.
    """

    patientId: str = Field(
        ...,
        validation_alias="patient_id",
        description="Patient ID, e.g. 'P001'"
    )
    deviceId: Optional[str] = Field(
        None,
        validation_alias="device_id",
        description="Device ID, e.g. 'DEV001'"
    )
    status: Literal["normal", "warning", "critical"] = Field(
        ..., description="Status computed by D2"
    )
    trend: Optional[Literal["up", "down", "stable"]] = Field(
        None, description="Trend computed from recent history"
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
