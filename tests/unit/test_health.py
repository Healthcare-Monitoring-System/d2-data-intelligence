"""Sanity check: API app imports and liveness route responds."""

from __future__ import annotations

import sys
from pathlib import Path

# Repository root on path when pytest is run without editable install
_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from fastapi.testclient import TestClient

from d2.api.app import app

client = TestClient(app)


def test_live_ok() -> None:
    response = client.get("/live")
    assert response.status_code == 200
    body = response.json()
    assert body.get("status") == "ok"
