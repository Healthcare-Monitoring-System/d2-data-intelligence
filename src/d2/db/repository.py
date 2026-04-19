"""
Data access layer: insert vitals, upsert latest scores, query history for D3.

TODO (DB track):
  1) Implement insert_raw_reading, insert_score, get_patient_history, get_dashboard_summary.
  2) Every score row should store: model_version, ruleset_version, feature_schema_version, created_at.
  3) Use transactions when writing Kafka offset + DB row if you implement exactly-once patterns.

API track: call these from FastAPI route handlers; Streaming track: call from worker after inference.
"""

from __future__ import annotations

from typing import Any


async def insert_score(session: Any, payload: dict) -> None:
    """Persist one scoring result. Implement with your ORM or Core."""
    raise NotImplementedError("Implement insert_score")
