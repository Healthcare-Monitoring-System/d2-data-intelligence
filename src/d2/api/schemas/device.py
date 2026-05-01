"""Device and response schemas for vitals endpoints."""

from typing import Optional, Literal
from pydantic import BaseModel, Field, ConfigDict


class DeviceInfo(BaseModel):
    """Device information."""

    id: str
    type: str
    name: str
    status: str
    batteryLevel: Optional[int] = Field(None, validation_alias="battery_level")
    signalStrength: Optional[int] = Field(None, validation_alias="signal_strength")
    lastSync: Optional[str] = Field(None, validation_alias="last_sync")
    assignedPatient: Optional[str] = Field(None, validation_alias="assigned_patient")
    firmware: Optional[str] = None

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class LatestResponse(BaseModel):
    """Latest vital reading response."""

    reading: "BaseModel"


class HistoryResponse(BaseModel):
    """Historical vital readings response."""

    items: list["BaseModel"]
    count: int


class DashboardSummary(BaseModel):
    """Dashboard summary statistics."""

    windowMinutes: int = Field(..., validation_alias="window_minutes", serialization_alias="window_minutes")
    critical: int = 0
    warning: int = 0
    normal: int = 0

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
