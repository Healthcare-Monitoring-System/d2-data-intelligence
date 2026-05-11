import pytest
from fastapi.testclient import TestClient
from datetime import datetime, timezone
from d2.api.app import app
from d2.api.deps import get_db
from d2.db import repository

@pytest.fixture(autouse=True)
def clear_overrides():
    app.dependency_overrides.clear()
    yield
    app.dependency_overrides.clear()

async def fake_db():
    yield None

app.dependency_overrides[get_db] = fake_db
client = TestClient(app)

def test_get_alerts(monkeypatch):
    async def fake_list(session, limit=500, patient_id=None):
        return [{"id": 1, "device_id": "d1", "patient_id": patient_id, "ts": datetime.now(timezone.utc), "severity": "warning", "reason": "test", "acknowledged": False, "patient_full_name": "John Doe"}]

    monkeypatch.setattr(repository, "list_live_alerts", fake_list)
    
    response = client.get("/api/alerts")
    assert response.status_code == 200
    assert response.json()[0]["patientId"] == ""

def test_get_alerts_with_patient_id(monkeypatch):
    async def fake_list(session, limit=500, patient_id=None):
        assert patient_id == 456
        return [{"id": 1, "device_id": "d1", "patient_id": 456, "ts": datetime.now(timezone.utc), "severity": "warning", "reason": "test", "acknowledged": False, "patient_full_name": "Patient X"}]

    monkeypatch.setattr(repository, "list_live_alerts", fake_list)
    
    response = client.get("/api/alerts?patient_id=456")
    assert response.status_code == 200
    assert response.json()[0]["patientId"] == "P456"

def test_acknowledge_alert_not_found(monkeypatch):
    async def fake_execute(*args, **kwargs):
        class MockResult:
            def scalar_one_or_none(self):
                return None
        return MockResult()

    monkeypatch.setattr("d2.api.deps.AsyncSession.execute", fake_execute, raising=False)
    
    # We also need to mock the session execute directly since it's a fake_db yielding None
    # Let's just override the route dependency with a mock session
    class MockSession:
        async def execute(self, *args, **kwargs):
            class MockResult:
                def scalar_one_or_none(self):
                    return None
            return MockResult()
            
    async def fake_mock_db():
        yield MockSession()
        
    app.dependency_overrides[get_db] = fake_mock_db
    
    response = client.patch("/api/alerts/999/acknowledge")
    assert response.status_code == 404
