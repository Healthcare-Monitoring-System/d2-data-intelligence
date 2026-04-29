"""Patient API routes."""

from datetime import datetime
from fastapi import APIRouter, HTTPException
from d2.api.schemas.patient import Patient, PatientListResponse, PatientSummary, EmergencyContact

router = APIRouter(tags=["patients"])


# Mock patient data
MOCK_PATIENTS = [
    Patient(
        id="P001",
        name="John Doe",
        email="john.doe@example.com",
        age=45,
        gender="male",
        condition="Cardiac Monitoring",
        status="warning",
        assignedDoctor="D001",
        assignedDoctorName="Dr. Sarah Smith",
        admissionDate="2026-04-20",
        roomNumber="305",
        contactNumber="+1-555-0101",
        emergencyContact=EmergencyContact(
            name="Jane Doe",
            phone="+1-555-0102",
            relationship="Spouse",
        ),
        devices=["DEV001", "DEV002"],
        lastUpdated="2026-04-29T07:14:10Z",
    ),
    Patient(
        id="P002",
        name="Mary Smith",
        email="mary.smith@example.com",
        age=62,
        gender="female",
        condition="Post-Surgery Recovery",
        status="normal",
        assignedDoctor="D001",
        assignedDoctorName="Dr. Sarah Smith",
        admissionDate="2026-04-25",
        roomNumber="310",
        contactNumber="+1-555-0103",
        emergencyContact=EmergencyContact(
            name="Robert Smith",
            phone="+1-555-0104",
            relationship="Son",
        ),
        devices=["DEV003"],
        lastUpdated="2026-04-29T07:10:05Z",
    ),
    Patient(
        id="P003",
        name="Robert Johnson",
        email="robert.johnson@example.com",
        age=38,
        gender="male",
        condition="Respiratory Monitoring",
        status="critical",
        assignedDoctor="D002",
        assignedDoctorName="Dr. Michael Brown",
        admissionDate="2026-04-28",
        roomNumber="215",
        contactNumber="+1-555-0105",
        emergencyContact=EmergencyContact(
            name="Linda Johnson",
            phone="+1-555-0106",
            relationship="Sister",
        ),
        devices=["DEV004", "DEV005"],
        lastUpdated="2026-04-29T07:12:30Z",
    ),
]


@router.get("/patients", response_model=PatientListResponse)
async def get_patients() -> PatientListResponse:
    """
    Get list of all patients.

    Returns:
        PatientListResponse: List of patients with all details.
    """
    return PatientListResponse(patients=MOCK_PATIENTS)


@router.get("/patients/summary", response_model=PatientSummary)
async def get_patients_summary() -> PatientSummary:
    """
    Get dashboard summary of patient counts by status.

    Returns:
        PatientSummary: Aggregated counts of patients by status.
    """
    total = len(MOCK_PATIENTS)
    critical = sum(1 for p in MOCK_PATIENTS if p.status == "critical")
    warning = sum(1 for p in MOCK_PATIENTS if p.status == "warning")
    normal = sum(1 for p in MOCK_PATIENTS if p.status == "normal")

    return PatientSummary(total=total, critical=critical, warning=warning, normal=normal)


@router.get("/patients/{patient_id}", response_model=Patient)
async def get_patient(patient_id: str) -> Patient:
    """
    Get a single patient by ID.

    Args:
        patient_id: The patient ID (e.g., 'P001')

    Returns:
        Patient: The patient object if found.

    Raises:
        HTTPException: 404 if patient not found.
    """
    for patient in MOCK_PATIENTS:
        if patient.id == patient_id:
            return patient

    raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")
