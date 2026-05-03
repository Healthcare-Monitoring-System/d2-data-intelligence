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
    INSERT INTO alerts (device_id, patient_id, ts, severity, reason, payload)
    VALUES (:device_id, :patient_id, :ts, :severity, :reason, CAST(:payload AS JSONB))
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
    SELECT a.id, a.device_id, a.patient_id, a.ts, a.severity, a.reason, a.payload, a.acknowledged,
           p.full_name AS patient_full_name
    FROM alerts a
    LEFT JOIN patients p ON p.id = a.patient_id
    WHERE (CAST(:device_id AS TEXT) IS NULL OR a.device_id = CAST(:device_id AS TEXT))
    ORDER BY a.ts DESC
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

    params = {
        **alert,
        "patient_id": alert.get("patient_id"),
        "payload": json.dumps(alert.get("payload") or {}, default=str),
    }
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


# --- Domain tables (patients / devices / API /api routes) ----------------------------

_SELECT_ALL_PATIENTS = text(
    """
    SELECT id, full_name, date_of_birth, gender, notes,
           email, contact_number, avatar_url,
           admitted_at, discharged_at,
           created_at, updated_at
    FROM patients
    ORDER BY id
    """
)

_SELECT_CURRENT_DEVICES_FOR_PATIENT = text(
    """
    SELECT DISTINCT device_id
    FROM patient_device_assignments
    WHERE patient_id = :patient_id AND valid_to IS NULL
    """
)

_SELECT_PRIMARY_DOCTOR = text(
    """
    SELECT u.id AS doctor_id, u.display_name
    FROM care_team ct
    JOIN users u ON u.id = ct.doctor_id
    WHERE ct.patient_id = :patient_id
    ORDER BY CASE WHEN ct.relationship = 'primary' THEN 0 ELSE 1 END, ct.doctor_id
    LIMIT 1
    """
)

_LIST_DEVICE_CATALOG = text(
    """
    SELECT d.device_id, d.label, d.hardware_model, d.firmware_version,
           d.registered_at, d.battery_level, d.device_type, d.connection_status
    FROM devices d
    ORDER BY d.device_id
    """
)

_ASSIGNED_PATIENT_FOR_DEVICE = text(
    """
    SELECT pda.patient_id
    FROM patient_device_assignments pda
    WHERE pda.device_id = :device_id AND pda.valid_to IS NULL
    LIMIT 1
    """
)

_DEVICE_LAST_SEEN = text(
    """
    SELECT MAX(ts) AS last_seen
    FROM vitals_readings
    WHERE device_id = :device_id
    """
)

_VITALS_FOR_PATIENT = text(
    """
    SELECT v.device_id, v.ts, v.pulse, v.blood_oxygen, v.temperature, v.overall_status
    FROM vitals_readings v
    WHERE (
        v.patient_id = :patient_id
        OR EXISTS (
            SELECT 1 FROM patient_device_assignments pda
            WHERE pda.patient_id = :patient_id
              AND pda.valid_to IS NULL
              AND pda.device_id = v.device_id
        )
    )
      AND (:since IS NULL OR v.ts >= :since)
      AND (:until IS NULL OR v.ts < :until)
    ORDER BY v.ts DESC
    LIMIT :limit
    """
)

_LIST_ALERTS_LIVE = text(
    """
    SELECT a.id, a.device_id, a.patient_id, a.ts, a.severity, a.reason, a.payload, a.acknowledged,
           p.full_name AS patient_full_name
    FROM alerts a
    LEFT JOIN patients p ON p.id = a.patient_id
    ORDER BY a.ts DESC
    LIMIT :limit
    """
)

_ACK_ALERT = text(
    """
    UPDATE alerts SET acknowledged = TRUE WHERE id = :id
    RETURNING id
    """
)


async def fetch_all_patients(session: AsyncSession) -> list[dict[str, Any]]:
    result = await session.execute(_SELECT_ALL_PATIENTS)
    return [dict(r) for r in result.mappings().all()]


async def fetch_current_devices_for_patient(
    session: AsyncSession,
    patient_id: int,
) -> list[str]:
    result = await session.execute(_SELECT_CURRENT_DEVICES_FOR_PATIENT, {"patient_id": patient_id})
    rows = result.mappings().all()
    return [str(r["device_id"]) for r in rows if r.get("device_id")]


async def fetch_primary_doctor(
    session: AsyncSession,
    patient_id: int,
) -> dict[str, Any] | None:
    result = await session.execute(_SELECT_PRIMARY_DOCTOR, {"patient_id": patient_id})
    row = result.mappings().first()
    return dict(row) if row else None


async def fetch_latest_overall_from_devices(
    session: AsyncSession,
    device_ids: list[str],
) -> tuple[str | None, datetime | None]:
    if not device_ids:
        return ("normal", None)
    stmt = text(
        """
        SELECT overall_status, ts
        FROM vitals_readings
        WHERE device_id = ANY(CAST(:dev_ids AS text[]))
        ORDER BY ts DESC
        LIMIT 1
        """
    )
    result = await session.execute(stmt, {"dev_ids": device_ids})
    row = result.mappings().first()
    if row is None:
        return ("normal", None)
    st = row.get("overall_status")
    status_str = str(st).lower() if st else "normal"
    if status_str not in ("normal", "warning", "critical"):
        status_str = "normal"
    return (status_str, row.get("ts"))


async def fetch_patient_by_id(session: AsyncSession, patient_id: int) -> dict[str, Any] | None:
    stmt = text(
        """
        SELECT id, full_name, date_of_birth, gender, notes,
               email, contact_number, avatar_url,
               admitted_at, discharged_at,
               created_at, updated_at
        FROM patients
        WHERE id = :patient_id
        """
    )
    result = await session.execute(stmt, {"patient_id": patient_id})
    row = result.mappings().first()
    return dict(row) if row else None


_DISTINCT_VITALS_DEVICES = text(
    """
    SELECT DISTINCT device_id
    FROM vitals_readings
    ORDER BY device_id
    """
)


async def list_device_catalog(session: AsyncSession) -> list[dict[str, Any]]:
    result = await session.execute(_LIST_DEVICE_CATALOG)
    return [dict(r) for r in result.mappings().all()]


async def list_device_ids_from_vitals(session: AsyncSession) -> list[str]:
    result = await session.execute(_DISTINCT_VITALS_DEVICES)
    return [str(r["device_id"]) for r in result.mappings().all()]


async def fetch_assigned_patient_for_device(session: AsyncSession, device_id: str) -> int | None:
    result = await session.execute(_ASSIGNED_PATIENT_FOR_DEVICE, {"device_id": device_id})
    row = result.mappings().first()
    if row is None or row["patient_id"] is None:
        return None
    return int(row["patient_id"])


async def fetch_device_last_seen(session: AsyncSession, device_id: str) -> datetime | None:
    result = await session.execute(_DEVICE_LAST_SEEN, {"device_id": device_id})
    row = result.mappings().first()
    return row["last_seen"] if row else None


async def fetch_vitals_for_patient_range(
    session: AsyncSession,
    patient_id: int,
    since: datetime,
    until: datetime,
    limit: int = 10000,
) -> list[dict[str, Any]]:
    result = await session.execute(
        _VITALS_FOR_PATIENT,
        {"patient_id": patient_id, "since": since, "until": until, "limit": limit},
    )
    return [dict(r) for r in result.mappings().all()]


async def list_live_alerts(session: AsyncSession, limit: int = 500) -> list[dict[str, Any]]:
    result = await session.execute(_LIST_ALERTS_LIVE, {"limit": limit})
    return [dict(r) for r in result.mappings().all()]


async def acknowledge_alert(session: AsyncSession, alert_id: int) -> bool:
    result = await session.execute(_ACK_ALERT, {"id": alert_id})
    row = result.first()
    changed = row is not None
    await session.commit()
    return changed


# ---------------------------------------------------------------------------
# model_predictions — MLP (horizon=0) and LSTM (horizon=30) per reading
# ---------------------------------------------------------------------------

_INSERT_PREDICTION = text(
    """
    INSERT INTO model_predictions (
        vitals_reading_id, device_id, ts,
        model_name, model_version,
        prediction_horizon_minutes,
        risk_score, risk_level, probabilities
    ) VALUES (
        :vitals_reading_id, :device_id, :ts,
        :model_name, :model_version,
        :prediction_horizon_minutes,
        :risk_score, :risk_level, CAST(:probabilities AS JSONB)
    )
    RETURNING id
    """
)


async def insert_prediction(
    session: AsyncSession,
    *,
    device_id: str,
    ts: datetime,
    reading_id: int | None,
    model_name: str,
    model_version: str,
    horizon_minutes: int,
    risk_score: float | None,
    risk_level: int | None,
    probabilities: list[float] | None,
) -> int:
    import json as _json

    params = {
        "vitals_reading_id": reading_id,
        "device_id": device_id,
        "ts": ts,
        "model_name": model_name,
        "model_version": model_version,
        "prediction_horizon_minutes": horizon_minutes,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "probabilities": _json.dumps(probabilities) if probabilities is not None else None,
    }
    result = await session.execute(_INSERT_PREDICTION, params)
    new_id = result.scalar_one()
    await session.commit()
    return int(new_id)
