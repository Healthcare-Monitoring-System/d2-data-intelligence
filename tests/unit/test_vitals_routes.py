"""Unit tests for the vitals REST endpoints — repository is monkey-patched, no DB."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

import pytest
from fastapi.testclient import TestClient

from d2.api.app import app
from d2.api.deps import get_db
from d2.db import repository


async def _fake_session():
    yield None  # routes only forward the session into repository.* (which we patch)


app.dependency_overrides[get_db] = _fake_session
client = TestClient(app)


def _sample_row(device_id: str = "device_1") -> dict:
    return {
        "device_id": device_id,
        "ts": datetime(2026, 4, 27, 12, 0, 0, tzinfo=timezone.utc),
        "pulse": 78,
        "blood_oxygen": 96.0,
        "temperature": 36.6,
        "is_falling": False,
        "is_moving": True,
        "contact_ok": True,
        "hr_status": "normal",
        "spo2_status": "normal",
        "temp_status": "normal",
        "overall_status": "normal",
        "risk_score": None,
        "model_version": "dev",
    }


def test_latest_returns_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_latest(session, device_id):
        assert device_id == "device_1"
        return _sample_row()

    monkeypatch.setattr(repository, "get_latest_for_device", fake_latest)
    response = client.get("/v1/devices/device_1/latest")
    assert response.status_code == 200
    body = response.json()
    assert body["reading"]["device_id"] == "device_1"
    assert body["reading"]["overall_status"] == "normal"


def test_latest_404_when_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_latest(session, device_id):
        return None

    monkeypatch.setattr(repository, "get_latest_for_device", fake_latest)
    response = client.get("/v1/devices/unknown/latest")
    assert response.status_code == 404


def test_history_returns_count(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_history(session, device_id, minutes=60, limit=1000):
        return [_sample_row() for _ in range(3)]

    monkeypatch.setattr(repository, "get_history", fake_history)
    response = client.get("/v1/devices/device_1/history?minutes=5")
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 3
    assert len(body["items"]) == 3


def test_dashboard_summary_passthrough(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_summary(session, minutes=15):
        return {"normal": 4, "warning": 1, "critical": 0, "unknown": 0}

    monkeypatch.setattr(repository, "get_dashboard_summary", fake_summary)
    response = client.get("/v1/dashboard/summary?minutes=10")
    assert response.status_code == 200
    body = response.json()
    assert body["normal"] == 4
    assert body["warning"] == 1
    assert body["window_minutes"] == 10


def test_alerts_filterable(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_list(session, device_id=None, limit=50):
        return [
            {
                "id": 1,
                "device_id": device_id or "device_1",
                "ts": datetime(2026, 4, 27, 12, 0, 0, tzinfo=timezone.utc),
                "severity": "critical",
                "reason": "spo2<90",
                "payload": {"blood_oxygen": 88.0},
                "acknowledged": False,
            }
        ]

    monkeypatch.setattr(repository, "list_alerts", fake_list)
    response = client.get("/v1/alerts?device_id=device_1")
    assert response.status_code == 200
    body = response.json()
    assert body[0]["severity"] == "critical"
    assert body[0]["device_id"] == "device_1"
