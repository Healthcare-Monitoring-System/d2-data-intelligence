"""Device management endpoints."""

from typing import List
from fastapi import APIRouter, HTTPException

from d2.api.schemas import DeviceInfo


router = APIRouter()

# Mock devices database
MOCK_DEVICES = [
    DeviceInfo(
        id="DEV001",
        type="heart_rate",
        name="CardioSense Pro",
        status="connected",
        batteryLevel=92,
        signalStrength=95,
        lastSync="2026-04-29T14:35:00Z",
        assignedPatient="P001",
        firmware="v2.1.0",
    ),
    DeviceInfo(
        id="DEV002",
        type="spo2",
        name="OxyMonitor X2",
        status="connected",
        batteryLevel=78,
        signalStrength=88,
        lastSync="2026-04-29T14:34:15Z",
        assignedPatient="P001",
        firmware="v1.8.5",
    ),
    DeviceInfo(
        id="DEV003",
        type="temperature",
        name="ThermoSync Plus",
        status="connected",
        batteryLevel=85,
        signalStrength=92,
        lastSync="2026-04-29T14:33:45Z",
        assignedPatient="P002",
        firmware="v3.0.2",
    ),
    DeviceInfo(
        id="DEV004",
        type="blood_pressure",
        name="PressureWatch Pro",
        status="disconnected",
        batteryLevel=25,
        signalStrength=30,
        lastSync="2026-04-29T12:15:00Z",
        assignedPatient="P003",
        firmware="v1.5.1",
    ),
    DeviceInfo(
        id="DEV005",
        type="multi_sensor",
        name="VitalHub 360",
        status="connected",
        batteryLevel=88,
        signalStrength=94,
        lastSync="2026-04-29T14:35:30Z",
        assignedPatient="P003",
        firmware="v2.5.3",
    ),
    DeviceInfo(
        id="DEV006",
        type="heart_rate",
        name="CardioSense Pro",
        status="error",
        batteryLevel=12,
        signalStrength=20,
        lastSync="2026-04-29T10:00:00Z",
        assignedPatient="P002",
        firmware="v2.1.0",
    ),
    DeviceInfo(
        id="DEV007",
        type="spo2",
        name="OxyMonitor X2",
        status="connected",
        batteryLevel=95,
        signalStrength=96,
        lastSync="2026-04-29T14:35:45Z",
        assignedPatient=None,
        firmware="v1.8.5",
    ),
    DeviceInfo(
        id="DEV008",
        type="temperature",
        name="ThermoSync Plus",
        status="connected",
        batteryLevel=72,
        signalStrength=85,
        lastSync="2026-04-29T14:33:00Z",
        assignedPatient="P001",
        firmware="v3.0.2",
    ),
]

# Map patients to their devices
PATIENT_DEVICES = {
    "P001": ["DEV001", "DEV002", "DEV008"],
    "P002": ["DEV003", "DEV006"],
    "P003": ["DEV004", "DEV005"],
}


@router.get("/devices", response_model=List[DeviceInfo], tags=["devices"])
def get_devices() -> List[DeviceInfo]:
    """Get all devices in the system.

    Returns list of all devices with their current status, battery level,
    signal strength, and patient assignment.
    """
    return MOCK_DEVICES


@router.get("/patients/{patient_id}/devices", response_model=List[DeviceInfo], tags=["devices"])
def get_patient_devices(patient_id: str) -> List[DeviceInfo]:
    """Get devices assigned to a specific patient.

    Args:
        patient_id: Patient ID (e.g. "P001")

    Returns:
        List of devices assigned to the patient

    Raises:
        HTTPException: 404 if patient has no devices
    """
    # Check if patient has devices
    if patient_id not in PATIENT_DEVICES or not PATIENT_DEVICES[patient_id]:
        raise HTTPException(
            status_code=404, detail=f"No devices found for patient {patient_id}"
        )

    # Get device IDs for this patient
    device_ids = PATIENT_DEVICES[patient_id]

    # Find the actual device objects
    patient_devices = [d for d in MOCK_DEVICES if d.id in device_ids]

    return patient_devices
