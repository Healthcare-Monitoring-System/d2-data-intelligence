"""
Data access layer for the API + worker.

Plain SQLAlchemy Core (no ORM models) keeps inserts cheap at 1 msg/sec/device
and avoids fighting async ORM identity-map quirks. Schema lives in
`migrations/0001_init.sql`; columns referenced here must match it.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


_INSERT_READING = text(
    """
    INSERT INTO vitals_readings (
        device_id, ts, pulse, blood_oxygen, temperature,
        is_falling, is_moving, contact_ok,
        hr_status, spo2_status, temp_status, overall_status,
        risk_score, model_version
    ) VALUES (
        :device_id, :ts, :pulse, :blood_oxygen, :temperature,
        :is_falling, :is_moving, :contact_ok,
        :hr_status, :spo2_status, :temp_status, :overall_status,
        :risk_score, :model_version
    )
    RETURNING id
    """
)

_INSERT_ALERT = text(
    """
    INSERT INTO alerts (device_id, ts, severity, reason, payload)
    VALUES (:device_id, :ts, :severity, :reason, CAST(:payload AS JSONB))
    RETURNING id
    """
)

_LATEST_FOR_DEVICE = text(
    """
    SELECT device_id, ts, pulse, blood_oxygen, temperature,
           is_falling, is_moving, contact_ok,
           hr_status, spo2_status, temp_status, overall_status,
           risk_score, model_version
    FROM vitals_readings
    WHERE device_id = :device_id
    ORDER BY ts DESC
    LIMIT 1
    """
)

_HISTORY = text(
    """
    SELECT device_id, ts, pulse, blood_oxygen, temperature,
           is_falling, is_moving, contact_ok,
           hr_status, spo2_status, temp_status, overall_status,
           risk_score, model_version
    FROM vitals_readings
    WHERE device_id = :device_id AND ts >= :since
    ORDER BY ts DESC
    LIMIT :limit
    """
)

_DASHBOARD_SUMMARY = text(
    """
    WITH latest AS (
        SELECT DISTINCT ON (device_id) device_id, overall_status
        FROM vitals_readings
        WHERE ts >= :since
        ORDER BY device_id, ts DESC
    )
    SELECT overall_status, COUNT(*) AS n
    FROM latest
    GROUP BY overall_status
    """
)

_LIST_DEVICES = text(
    """
    SELECT device_id,
           MAX(ts) AS last_seen,
           COUNT(*) AS reading_count
    FROM vitals_readings
    GROUP BY device_id
    ORDER BY last_seen DESC
    """
)

_LIST_ALERTS = text(
    """
    SELECT id, device_id, ts, severity, reason, payload, acknowledged
    FROM alerts
    WHERE (CAST(:device_id AS TEXT) IS NULL OR device_id = CAST(:device_id AS TEXT))
    ORDER BY ts DESC
    LIMIT :limit
    """
)


async def insert_reading(session: AsyncSession, row: dict[str, Any]) -> int:
    result = await session.execute(_INSERT_READING, row)
    new_id = result.scalar_one()
    await session.commit()
    return int(new_id)


async def insert_alert(session: AsyncSession, alert: dict[str, Any]) -> int:
    import json

    params = {**alert, "payload": json.dumps(alert.get("payload") or {}, default=str)}
    result = await session.execute(_INSERT_ALERT, params)
    new_id = result.scalar_one()
    await session.commit()
    return int(new_id)


async def get_latest_for_device(session: AsyncSession, device_id: str) -> dict[str, Any] | None:
    result = await session.execute(_LATEST_FOR_DEVICE, {"device_id": device_id})
    row = result.mappings().first()
    return dict(row) if row else None


async def get_history(
    session: AsyncSession,
    device_id: str,
    minutes: int = 60,
    limit: int = 1000,
) -> list[dict[str, Any]]:
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    result = await session.execute(
        _HISTORY,
        {"device_id": device_id, "since": since, "limit": limit},
    )
    return [dict(r) for r in result.mappings().all()]


async def get_dashboard_summary(session: AsyncSession, minutes: int = 15) -> dict[str, int]:
    """Count distinct devices by their most recent overall_status within the window."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    result = await session.execute(_DASHBOARD_SUMMARY, {"since": since})
    counts = {"normal": 0, "warning": 0, "critical": 0, "unknown": 0}
    for status, n in result.all():
        key = status if status in counts else "unknown"
        counts[key] += int(n)
    return counts


async def list_devices(session: AsyncSession) -> list[dict[str, Any]]:
    """List all known devices with last-seen timestamp and reading count."""
    result = await session.execute(_LIST_DEVICES)
    return [dict(r) for r in result.mappings().all()]


async def list_alerts(
    session: AsyncSession,
    device_id: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    result = await session.execute(_LIST_ALERTS, {"device_id": device_id, "limit": limit})
    return [dict(r) for r in result.mappings().all()]
