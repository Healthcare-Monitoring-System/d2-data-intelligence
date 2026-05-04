"""
Write scored vitals to InfluxDB 2.x (one point per reading).

Measurement: ``vitals``. Tags: ``device_id``, optional ``patient_id``.
Fields mirror the worker ``db_row`` dict. ``reading_id`` is kept as an optional tag for
future Postgres correlation but is no longer required (vitals_readings table removed).

No-op when ``Settings.influx_configured`` is false. Write failures are logged and do not fail Kafka processing.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS
from influxdb_client.domain.write_precision import WritePrecision

if TYPE_CHECKING:
    from d2.config import Settings

log = logging.getLogger(__name__)

MEASUREMENT = "vitals"


def maybe_vitals_influx_writer(settings: "Settings") -> "VitalsInfluxWriter | None":
    """Return a writer when URL + token are set; otherwise ``None``."""
    if not settings.influx_configured:
        return None
    return VitalsInfluxWriter(settings)


class VitalsInfluxWriter:
    def __init__(self, settings: "Settings") -> None:
        url = (settings.influx_url or "").strip().rstrip("/")
        token = (settings.influx_token or "").strip()
        self._org = settings.influx_org
        self._bucket = settings.influx_bucket
        self._client = InfluxDBClient(url=url, token=token, org=self._org)
        self._write_api = self._client.write_api(write_options=SYNCHRONOUS)
        log.info("InfluxDB writer enabled bucket=%s org=%s url=%s", self._bucket, self._org, url)

    def write(self, db_row: dict[str, Any], reading_id: int | None = None) -> None:
        try:
            point = _point_from_db_row(db_row, reading_id)
            self._write_api.write(bucket=self._bucket, org=self._org, record=point)
        except Exception:
            log.exception(
                "InfluxDB write failed device_id=%s",
                db_row.get("device_id"),
            )

    def close(self) -> None:
        try:
            self._write_api.close()
        finally:
            self._client.close()


def _point_from_db_row(db_row: dict[str, Any], reading_id: int | None = None) -> Point:
    ts = db_row["ts"]
    if getattr(ts, "tzinfo", None) is None:
        from datetime import timezone

        ts = ts.replace(tzinfo=timezone.utc)

    p = Point(MEASUREMENT).tag("device_id", str(db_row.get("device_id") or "unknown"))
    pid = db_row.get("patient_id")
    if pid is not None:
        p = p.tag("patient_id", str(pid))

    if reading_id is not None:
        p = p.field("reading_id", int(reading_id))

    pulse = db_row.get("pulse")
    if pulse is not None:
        p = p.field("pulse", int(pulse))
    bo = db_row.get("blood_oxygen")
    if bo is not None:
        p = p.field("blood_oxygen", float(bo))
    temp = db_row.get("temperature")
    if temp is not None:
        p = p.field("temperature", float(temp))

    p = p.field("is_falling", bool(db_row.get("is_falling")))
    p = p.field("is_moving", bool(db_row.get("is_moving")))
    p = p.field("contact_ok", bool(db_row.get("contact_ok")))

    for name in ("hr_status", "spo2_status", "temp_status", "overall_status", "model_version"):
        v = db_row.get(name)
        if v is not None and v != "":
            p = p.field(name, str(v))

    rs = db_row.get("risk_score")
    if rs is not None:
        p = p.field("risk_score", float(rs))

    p = p.time(ts, WritePrecision.NS)
    return p
