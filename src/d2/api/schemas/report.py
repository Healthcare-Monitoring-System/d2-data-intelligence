"""Report data schemas matching D3 expectations."""

from typing import List, Dict
from pydantic import BaseModel, Field, ConfigDict

from d2.api.schemas.patient import Patient
from d2.api.schemas.alert import LiveAlert
from d2.api.schemas.device import DeviceInfo


class VitalDataPoint(BaseModel):
    """Single data point in vital statistics."""

    timestamp: int = Field(..., description="Unix epoch ms")
    value: float = Field(..., description="Vital measurement value")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class VitalStatistics(BaseModel):
    """Statistics for a single vital measurement."""

    avg: float = Field(..., description="Average value")
    min: float = Field(..., description="Minimum value")
    max: float = Field(..., description="Maximum value")
    data: List[VitalDataPoint] = Field(..., description="All data points in period")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class VitalsReport(BaseModel):
    """Aggregated vitals for report period."""

    pulse_rate: VitalStatistics = Field(..., description="Heart rate statistics")
    spo2: VitalStatistics = Field(..., description="SpO2 statistics")
    temperature: VitalStatistics = Field(..., description="Temperature statistics")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ReportPeriod(BaseModel):
    """Report time period."""

    from_date: str = Field(..., alias="from", description="Start date (ISO 8601)")
    to_date: str = Field(..., alias="to", description="End date (ISO 8601)")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ReportData(BaseModel):
    """Complete report data for a patient in a period.

    Aggregates patient info, vitals statistics, alerts, and devices
    for PDF report generation or dashboard display.
    """

    patient: Patient = Field(..., description="Patient information")
    period: ReportPeriod = Field(..., description="Report period")
    vitals: VitalsReport = Field(..., description="Vitals statistics")
    alerts: List[LiveAlert] = Field(..., description="Alerts in period")
    devices: List[DeviceInfo] = Field(..., description="Patient's devices")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
