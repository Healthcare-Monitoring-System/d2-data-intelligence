import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timezone
from d2.api.app import app
from d2.api.deps import get_db, get_current_user
from d2.db import repository

# We need to clear overrides after each test if we change them
@pytest.fixture(autouse=True)
def clear_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()

async def fake_db():
    yield None

app.dependency_overrides[get_db] = fake_db
client = TestClient(app)

def test_get_alerts_as_doctor(monkeypatch):
    user = {"role": "doctor", "preferred_username": "dr_test"}
    app.dependency_overrides[get_current_user] = lambda: user

    async def fake_list(session, limit=500, patient_id=None):
        return [{"id": 1, "device_id": "d1", "patient_id": patient_id, "ts": datetime.now(timezone.utc), "severity": "warning", "reason": "test", "acknowledged": False, "patient_full_name": "John Doe"}]

    monkeypatch.setattr(repository, "list_live_alerts", fake_list)
    
    response = client.get("/api/alerts")
    assert response.status_code == 200
    assert response.json()[0]["patientId"] == "" # row_to_live_alert returns "" if patient_id is None

def test_get_alerts_as_patient(monkeypatch):
    user = {"role": "patient", "auth_subject_id": 123}
    app.dependency_overrides[get_current_user] = lambda: user

    async def fake_fetch_pid(session, auth_id):
        assert auth_id == 123
        return 456

    async def fake_list(session, limit=500, patient_id=None):
        assert patient_id == 456
        return [{"id": 1, "device_id": "d1", "patient_id": 456, "ts": datetime.now(timezone.utc), "severity": "warning", "reason": "test", "acknowledged": False, "patient_full_name": "Patient X"}]

    monkeypatch.setattr(repository, "fetch_patient_id_by_auth_subject", fake_fetch_pid)
    monkeypatch.setattr(repository, "list_live_alerts", fake_list)
    
    response = client.get("/api/alerts")
    assert response.status_code == 200
    assert response.json()[0]["patientId"] == "P456"

def test_get_alerts_patient_not_found(monkeypatch):
    user = {"role": "patient", "auth_subject_id": 123}
    app.dependency_overrides[get_current_user] = lambda: user

    async def fake_fetch_pid(session, auth_id):
        return None

    monkeypatch.setattr(repository, "fetch_patient_id_by_auth_subject", fake_fetch_pid)
    
    response = client.get("/api/alerts")
    assert response.status_code == 403
    assert "Patient profile not found" in response.text
