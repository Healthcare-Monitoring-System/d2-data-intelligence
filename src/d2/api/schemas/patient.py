"""Patient schemas matching D3 expectations."""

from typing import Optional
from datetime import datetime
from pydantic import BaseModel, Field, ConfigDict


class EmergencyContact(BaseModel):
    """Emergency contact information."""

    name: str
    phone: str
    relationship: str

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class Patient(BaseModel):
    """Patient object as expected by D3."""

    id: str = Field(..., description="Patient ID, e.g. 'P001'")
    name: str
    email: str
    age: int
    gender: str = Field(..., description="'male', 'female', or 'other'")
    condition: str = Field(..., description="e.g. 'Cardiac Monitoring', 'Post-Surgery Recovery'")
    status: str = Field(
        ..., description="Latest risk status: 'critical', 'warning', or 'normal'"
    )
    assignedDoctor: Optional[str] = Field(None, validation_alias="assigned_doctor", description="Doctor ID, e.g. 'D001'")
    assignedDoctorName: Optional[str] = Field(None, validation_alias="assigned_doctor_name", description="Doctor's full name")
    admissionDate: str = Field(..., validation_alias="admission_date", description="ISO 8601 date")
    roomNumber: Optional[str] = Field(None, validation_alias="room_number", description="Hospital room number")
    contactNumber: Optional[str] = Field(None, validation_alias="contact_number", description="Contact phone number")
    emergencyContact: Optional[EmergencyContact] = Field(None, validation_alias="emergency_contact", description="Emergency contact details")
    devices: list[str] = Field(default_factory=list, description="Array of assigned device IDs")
    lastUpdated: str = Field(..., validation_alias="last_updated", description="ISO 8601 datetime")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class PatientListResponse(BaseModel):
    """Response containing list of patients."""

    patients: list[Patient] = Field(..., description="List of patient objects")


class PatientSummary(BaseModel):
    """Dashboard aggregation of patient counts."""

    total: int = Field(..., description="Total patients assigned to the doctor")
    critical: int = Field(..., description="Count with status 'critical'")
    warning: int = Field(..., description="Count with status 'warning'")
    normal: int = Field(..., description="Count with status 'normal'")
