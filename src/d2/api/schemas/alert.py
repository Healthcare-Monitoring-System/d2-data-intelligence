"""Alert schemas matching D3 expectations."""

from typing import Literal, Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class AlertPayload(BaseModel):
    """Alert payload that D2 sends to D3 via Socket.IO.

    When D2's anomaly detection identifies an issue, send this to D3.
    D3 automatically adds `id`, `timestamp`, and `acknowledged: false` on receipt.
    """

    patientId: str = Field(..., validation_alias="patient_id", description="Patient ID, e.g. 'P001'")
    patientName: str = Field(..., validation_alias="patient_name", description="Patient name, e.g. 'John Doe'")
    message: str = Field(
        ..., description="Human-readable message, e.g. 'Heart rate critically high: 135 bpm'"
    )
    severity: Literal["critical", "warning", "info"] = Field(
        ..., description="Alert severity level"
    )

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class Alert(AlertPayload):
    """Stored alert object in D3 system.

    This is what D3 maintains internally after receiving an AlertPayload.
    """

    id: str = Field(..., description="Auto-generated UUID")
    timestamp: datetime = Field(..., description="When the alert was created")
    acknowledged: bool = Field(default=False, description="Whether alert has been acknowledged")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class LiveAlert(BaseModel):
    """Alert stored in D2 system as seen by D3.

    Matches D3 expectations for alert listing and management.
    """

    id: str = Field(..., description="Auto-generated UUID")
    patientId: str = Field(..., validation_alias="patient_id", description="Patient ID, e.g. 'P001'")
    patientName: str = Field(..., validation_alias="patient_name", description="Patient name, e.g. 'John Doe'")
    message: str = Field(..., description="Human-readable alert message")
    severity: Literal["critical", "warning", "info"] = Field(
        ..., description="Alert severity level"
    )
    timestamp: int = Field(..., description="Unix epoch ms when alert was created")
    acknowledged: bool = Field(default=False, description="Whether alert has been acknowledged")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class AcknowledgeAlertResponse(BaseModel):
    """Response when acknowledging an alert."""

    success: bool = Field(..., description="Whether acknowledgment succeeded")
    message: Optional[str] = Field(None, description="Optional status message")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class LegacyAlert(BaseModel):
    """v1 alert schema matching the ``alerts`` table (no vitals_readings in Postgres).

    Vitals snapshot columns capture the sensor state at the moment the alert fired.
    ``severity`` is derived from the hr/spo2/temp status columns in the query layer.
    """

    id: int = Field(..., description="Alert ID from database")
    device_id: str = Field(..., description="Device ID, e.g. 'device_1'")
    ts: datetime = Field(..., description="Timestamp when alert triggered")
    severity: Literal["critical", "warning", "info"] = Field(..., description="Derived severity")
    reason: str = Field(..., description="Reason for alert, e.g. 'spo2<90'")
    acknowledged: bool = Field(default=False, description="Whether alert acknowledged")
    pulse: Optional[int] = Field(None, description="Heart rate at alert time (bpm)")
    blood_oxygen: Optional[float] = Field(None, description="SpO2 at alert time (%)")
    temperature: Optional[float] = Field(None, description="Temperature at alert time (°C)")
    is_falling: bool = Field(default=False, description="Fall detected at alert time")
    is_moving: bool = Field(default=False, description="Motion detected at alert time")
    hr_status: Optional[str] = Field(None, description="HR vital_status at alert time")
    spo2_status: Optional[str] = Field(None, description="SpO2 vital_status at alert time")
    temp_status: Optional[str] = Field(None, description="Temp vital_status at alert time")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
