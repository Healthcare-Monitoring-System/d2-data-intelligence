"""
D2 streaming worker — consumes raw vitals from Kafka, scores them, persists,
and re-publishes enriched events / alerts.

Live path:
    Kafka topic ``pulse-data`` (D1)
       -> normalize()
       -> Postgres demographics (patient_device_assignments → patient → user),
          cached per device (~15 min TTL) for age / gender on the latest reading
       -> per-device rolling deque (1h @ 1Hz, capped)
       -> d2.features.vitals_window.build_feature_row
       -> d2.models.inference.score_window (MLP; graceful fallback: threshold-only)
       -> optional d2.models.inference.score_sequence (LSTM) with same age / sex
       -> InfluxDB (optional) + Postgres ``model_predictions`` (throttled: risk_level change,
          periodic snapshot, or seed row if none exists yet for device+model; MLP falls back
          to threshold level when checkpoint missing) + Kafka ``vitals.scored``
       -> on critical / fall: Postgres ``alerts`` + Kafka ``alerts``

Run:
    python -m d2.streaming.worker
"""

from __future__ import annotations

import utils.net
import utils.clients
import utils.http_session
import utils.transport
import utils.session
import asyncio
import logging
import signal
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any

from kafka.errors import CommitFailedError

from d2.config import Settings, get_settings, resolve_repo_relative_path
from d2.db.connection import get_session_maker
from d2.db import repository
from d2.influx import VitalsInfluxWriter, maybe_vitals_influx_writer
from d2.features.vitals_window import build_feature_row
from d2.models import inference
from d2.models.inference import LoadedModel
from prometheus_client import start_http_server
from d2.observability.metrics import (
    ALERT_DELIVERY_ATTEMPTS,
    ALERT_DELIVERY_FAILURES,
    ALERTS_EMITTED,
    ANOMALY_RESULTS,
    MESSAGES_FAILED,
    MESSAGES_PROCESSED,
    PROCESSING_SECONDS,
    ML_PREDICTIONS_TOTAL,
    ML_RISK_LEVEL_CHANGES,
    ML_INFERENCE_SECONDS,
    D2_MODEL_PREDICTIONS_TOTAL,
    D2_MODEL_INFERENCE_SECONDS,
    D2_MODEL_INFERENCE_FAILURES_TOTAL,
    VITALS_RECEIVED,
    VITALS_REJECTED,
)
from d2.streaming.kafka_io import create_consumer, create_producer

# LSTM needs at least this many history entries before it can score.
_LSTM_MIN_HISTORY = 60

log = logging.getLogger(__name__)

# Per-device history for the 1h feature window. 4000 ≈ 67 minutes at 1Hz with headroom.
_HISTORY_MAXLEN = 4000

# Demographics from Postgres — refresh periodically so assignment / profile edits propagate.
_DEMOGRAPHICS_CACHE_TTL_SEC = 900.0
_demo_cache: dict[str, tuple[float, dict[str, Any]]] = {}

# (device_id, model_name, horizon_minutes) -> (last_persisted_risk_level, last_persisted_at UTC)
_prediction_persist_state: dict[tuple[str, str, int], tuple[int | None, datetime]] = {}
# Keys we've confirmed already have ≥1 row in Postgres this process (skips repeated EXISTS).
_prediction_db_nonempty: set[tuple[str, str, int]] = set()


def _norm_risk_level(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _prediction_insert_needed(
    key: tuple[str, str, int],
    new_risk_level: int | None,
    snapshot_interval_sec: int,
) -> bool:
    """True when we should INSERT a model_predictions row (change or heartbeat)."""
    now = datetime.now(timezone.utc)
    prev = _prediction_persist_state.get(key)
    if prev is None:
        return True
    last_level, last_at = prev
    if last_level != new_risk_level:
        return True
    if snapshot_interval_sec > 0 and (now - last_at) >= timedelta(seconds=snapshot_interval_sec):
        return True
    return False


def _prediction_mark_persisted(key: tuple[str, str, int], new_risk_level: int | None) -> None:
    _prediction_persist_state[key] = (_norm_risk_level(new_risk_level), datetime.now(timezone.utc))
    _prediction_db_nonempty.add(key)


def _risk_level_from_features(features: dict[str, Any]) -> int:
    """Map threshold ``overall_status`` to 0/1/2 when no neural MLP score is available."""
    o = str(features.get("overall_status") or "normal").strip().lower()
    if o == "critical":
        return 2
    if o == "warning":
        return 1
    return 0


async def _prediction_exists_in_db(
    session_maker: Any,
    device_id: str,
    model_name: str,
    horizon_minutes: int,
) -> bool:
    async with session_maker() as session:
        return await repository.prediction_exists_for_device_model(
            session,
            device_id=device_id,
            model_name=model_name,
            horizon_minutes=horizon_minutes,
        )


def _prediction_should_persist(
    loop: asyncio.AbstractEventLoop,
    session_maker: Any,
    key: tuple[str, str, int],
    new_risk_level: int | None,
    snapshot_interval_sec: int,
) -> bool:
    """Insert on level change / heartbeat, or when Postgres has no row yet for this key."""
    if _prediction_insert_needed(key, new_risk_level, snapshot_interval_sec):
        return True
    if key in _prediction_db_nonempty:
        return False
    try:
        exists = loop.run_until_complete(
            _prediction_exists_in_db(session_maker, key[0], key[1], key[2])
        )
    except Exception:
        log.exception("prediction_exists check failed key=%s", key)
        return True
    if exists:
        _prediction_db_nonempty.add(key)
        return False
    return True

# Track per-device overall_status to record transitions for monitoring.
_PREVIOUS_RISK_LEVELS: dict[str, str] = {}


def normalize(value: dict[str, Any]) -> dict[str, Any]:
    """Map D1 wire fields to our internal column names. Drop accel/gyro per spec."""
    pulse = _to_int(value.get("pulse"))
    blood_oxygen = _to_float(value.get("blood_oxygen"))
    temperature = _to_float(value.get("temperature"))
    ts_raw = value.get("timestamp")
    ts = (
        datetime.fromtimestamp(float(ts_raw), tz=timezone.utc)
        if ts_raw is not None
        else datetime.now(tz=timezone.utc)
    )
    return {
        "device_id": str(value.get("device_id") or "unknown"),
        "ts": ts,
        "pulse": pulse,
        "blood_oxygen": blood_oxygen,
        "temperature": temperature,
        "is_falling": bool(value.get("IsFalling", value.get("is_falling", False))),
        "is_moving": bool(value.get("IsMoving", value.get("is_moving", False))),
        "contact_ok": bool((pulse or 0) > 0 and (blood_oxygen or 0) > 0),
    }


def to_feature_input(
    row: dict[str, Any],
    *,
    demographics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Adapter to the field names ``build_feature_row`` understands.

    ``demographics`` comes from Postgres (linked user for the device's current patient).
    Only the latest deque entry needs age/gender — ``build_feature_row`` reads the last row.
    """
    out: dict[str, Any] = {
        "device_id": row["device_id"],
        "timestamp": row["ts"],
        "pulse_rate": row["pulse"],
        "spo2": row["blood_oxygen"],
        "temperature": row["temperature"],
    }
    if demographics:
        if demographics.get("age") is not None:
            out["age"] = demographics["age"]
        if demographics.get("gender") is not None:
            out["gender"] = demographics["gender"]
    return out


def to_db_row(
    row: dict[str, Any],
    features: dict[str, Any],
    score: dict[str, Any],
    model_version: str,
) -> dict[str, Any]:
    """Shape a db_row dict used for InfluxDB writes, alert building, and predictions."""
    return {
        **row,
        "hr_status": features.get("hr_status"),
        "spo2_status": features.get("spo2_status"),
        "temp_status": features.get("temp_status"),
        "overall_status": score.get("overall_status") or features.get("overall_status"),
        "risk_score": score.get("risk_score"),
        "model_version": score.get("model_version") or model_version,
    }


def build_alert(db_row: dict[str, Any]) -> dict[str, Any]:
    """Pack one alert. `reason` is a short human-readable trigger summary."""
    triggers: list[str] = []
    if db_row.get("hr_status") in {"warning", "critical"}:
        triggers.append(f"hr={db_row.get('pulse')} ({db_row['hr_status']})")
    if db_row.get("spo2_status") in {"warning", "critical"}:
        triggers.append(f"spo2={db_row.get('blood_oxygen')} ({db_row['spo2_status']})")
    if db_row.get("temp_status") in {"warning", "critical"}:
        triggers.append(f"temp={db_row.get('temperature')} ({db_row['temp_status']})")
    if db_row.get("is_falling"):
        triggers.append("fall_detected")
    return {
        "device_id": db_row["device_id"],
        "patient_id": db_row.get("patient_id"),
        "ts": db_row["ts"],
        "pulse": db_row.get("pulse"),
        "blood_oxygen": db_row.get("blood_oxygen"),
        "temperature": db_row.get("temperature"),
        "is_falling": bool(db_row.get("is_falling")),
        "is_moving": bool(db_row.get("is_moving")),
        "hr_status": db_row.get("hr_status"),
        "spo2_status": db_row.get("spo2_status"),
        "temp_status": db_row.get("temp_status"),
        "reason": "; ".join(triggers) or "threshold_breach",
    }


def run_worker() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    settings = get_settings()
    if settings.worker_metrics_enabled:
        start_http_server(settings.worker_metrics_port, addr=settings.worker_metrics_host)
        log.info(
            "worker metrics listening on %s:%s",
            settings.worker_metrics_host,
            settings.worker_metrics_port,
        )

    consumer = create_consumer(settings)
    producer = create_producer(settings)
    session_maker = get_session_maker(settings)
    influx_writer: VitalsInfluxWriter | None = maybe_vitals_influx_writer(settings)

    history: dict[str, deque[dict[str, Any]]] = defaultdict(lambda: deque(maxlen=_HISTORY_MAXLEN))

    model = _try_load_model(settings)
    lstm_model = _try_load_lstm_model(settings)

    # One persistent event loop for the whole worker lifetime: asyncpg connections
    # are bound to the loop they were created on, so repeated asyncio.run() would
    # close their transport. Reusing a single loop fixes that.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    stop = False

    def _shutdown(signum: int, _frame: Any) -> None:
        nonlocal stop
        log.info("received signal %s — shutting down after current message", signum)
        stop = True

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    log.info("worker started; waiting for messages on %s", settings.kafka_topic_vitals_raw)
    try:
        for msg in consumer:
            if stop:
                break
            t0 = time.perf_counter()
            try:
                _process_one(
                    msg,
                    history,
                    model,
                    settings,
                    session_maker,
                    producer,
                    loop,
                    influx_writer,
                    lstm_model=lstm_model,
                )
                MESSAGES_PROCESSED.labels(topic=settings.kafka_topic_vitals_raw).inc()
                try:
                    consumer.commit()
                except CommitFailedError:
                    # Consumer was temporarily evicted (rebalance). The message
                    # was processed and persisted — skip the commit and continue.
                    # Kafka will redeliver the message to another consumer in the
                    # group, which is acceptable under at-least-once semantics.
                    log.warning(
                        "offset commit skipped (rebalance) offset=%s partition=%s",
                        getattr(msg, "offset", None),
                        getattr(msg, "partition", None),
                    )
            except Exception:
                log.exception(
                    "failed offset=%s partition=%s — not committing",
                    getattr(msg, "offset", None),
                    getattr(msg, "partition", None),
                )
                MESSAGES_FAILED.labels(
                    topic=settings.kafka_topic_vitals_raw, stage="process"
                ).inc()
            finally:
                PROCESSING_SECONDS.observe(time.perf_counter() - t0)
    finally:
        log.info("flushing producer + closing consumer")
        try:
            producer.flush(timeout=5)
        finally:
            producer.close()
            consumer.close()
            if influx_writer is not None:
                try:
                    influx_writer.close()
                except Exception:
                    log.exception("InfluxDB client close failed")
            try:
                loop.run_until_complete(_dispose())
            finally:
                loop.close()


def _process_one(
    msg: Any,
    history: dict[str, deque[dict[str, Any]]],
    model: Any,
    settings: Settings,
    session_maker: Any,
    producer: Any,
    loop: asyncio.AbstractEventLoop,
    influx_writer: VitalsInfluxWriter | None,
    *,
    lstm_model: Any = None,
) -> None:
    row = normalize(msg.value)
    if not _valid_row(row):
        VITALS_REJECTED.labels(topic=settings.kafka_topic_vitals_raw, reason="invalid_payload").inc()
        return
    VITALS_RECEIVED.labels(topic=settings.kafka_topic_vitals_raw).inc()
    dem = loop.run_until_complete(_fetch_demographics_cached(session_maker, row["device_id"]))
    history[row["device_id"]].append(to_feature_input(row, demographics=dem))
    features = build_feature_row(list(history[row["device_id"]]))

    score: dict[str, Any] = {}
    if model is not None:
        try:
            with ML_INFERENCE_SECONDS.time():
                with D2_MODEL_INFERENCE_SECONDS.labels(model="mlp").time():
                    score = inference.score_window(features, model) or {}
            ML_PREDICTIONS_TOTAL.inc()
            D2_MODEL_PREDICTIONS_TOTAL.labels(model="mlp").inc()
        except Exception:
            log.exception("score_window failed; falling back to thresholds")
            D2_MODEL_INFERENCE_FAILURES_TOTAL.labels(model="mlp", stage="score_window").inc()
            MESSAGES_FAILED.labels(
                topic=settings.kafka_topic_vitals_raw, stage="score"
            ).inc()

    db_row = to_db_row(row, features, score, settings.model_version)
    ANOMALY_RESULTS.labels(status=db_row.get("overall_status") or "unknown").inc()
    device_id = row["device_id"]
    old_level = _PREVIOUS_RISK_LEVELS.get(device_id)
    new_level = db_row.get("overall_status")
    if old_level is not None and new_level is not None and old_level != new_level:
        ML_RISK_LEVEL_CHANGES.labels(from_level=old_level, to_level=new_level).inc()
    if new_level is not None:
        _PREVIOUS_RISK_LEVELS[device_id] = str(new_level)

    # Auto-register device on first sight (alerts table has FK to devices).
    loop.run_until_complete(_upsert_device(session_maker, row["device_id"]))

    # vitals_readings table removed — raw readings live in InfluxDB only.
    # Write to InfluxDB immediately; reading_id is not needed for predictions.
    if influx_writer is not None:
        influx_writer.write(db_row)

    # Persist MLP row — neural score when checkpoint loads; else threshold-only level.
    # Throttled in memory; if that would skip but Postgres has no row for this device+model, seed one.
    mlp_key = (row["device_id"], "mlp_risk", 0)
    if model is not None and score:
        mlp_level = _norm_risk_level(score.get("risk_level"))
        mlp_risk_score = score.get("risk_score")
        mlp_probs = score.get("risk_probabilities")
    else:
        mlp_level = _risk_level_from_features(features)
        mlp_risk_score = None
        mlp_probs = None

    if _prediction_should_persist(
        loop,
        session_maker,
        mlp_key,
        mlp_level,
        settings.model_prediction_snapshot_interval_sec,
    ):
        loop.run_until_complete(
            _persist_prediction(
                session_maker,
                device_id=row["device_id"],
                ts=row["ts"],
                reading_id=None,
                model_name="mlp_risk",
                model_version=settings.model_version,
                horizon_minutes=0,
                risk_score=mlp_risk_score,
                risk_level=mlp_level,
                probabilities=mlp_probs,
            )
        )
        _prediction_mark_persisted(mlp_key, mlp_level)

    # LSTM future-risk prediction (30-min horizon) when enough history is buffered.
    if lstm_model is not None and isinstance(lstm_model, LoadedModel):
        hist_list = list(history[row["device_id"]])
        if len(hist_list) >= _LSTM_MIN_HISTORY:
            try:
                lstm_age = float(dem["age"]) if dem.get("age") is not None else None
                lstm_sex = float(dem["gender_num"]) if dem.get("gender_num") is not None else None
                with D2_MODEL_INFERENCE_SECONDS.labels(model="lstm").time():
                    future_score = inference.score_sequence(
                        hist_list,
                        lstm_model,
                        age=lstm_age,
                        sex_encoded=lstm_sex,
                    )
                D2_MODEL_PREDICTIONS_TOTAL.labels(model="lstm").inc()
                lstm_horizon = int(lstm_model.horizon_min)
                lstm_key = (row["device_id"], "lstm_risk", lstm_horizon)
                lstm_level = _norm_risk_level(future_score.get("future_risk_level"))
                if _prediction_should_persist(
                    loop,
                    session_maker,
                    lstm_key,
                    lstm_level,
                    settings.model_prediction_snapshot_interval_sec,
                ):
                    loop.run_until_complete(
                        _persist_prediction(
                            session_maker,
                            device_id=row["device_id"],
                            ts=row["ts"],
                            reading_id=None,
                            model_name="lstm_risk",
                            model_version=settings.model_version,
                            horizon_minutes=lstm_horizon,
                            risk_score=future_score.get("future_risk_score"),
                            risk_level=lstm_level,
                            probabilities=future_score.get("future_risk_probabilities"),
                        )
                    )
                    _prediction_mark_persisted(lstm_key, lstm_level)
            except Exception:
                log.exception("LSTM score_sequence failed — skipping future prediction")
                D2_MODEL_INFERENCE_FAILURES_TOTAL.labels(model="lstm", stage="score_sequence").inc()
                MESSAGES_FAILED.labels(
                    topic=settings.kafka_topic_vitals_raw, stage="lstm_score"
                ).inc()

    producer.send(
        settings.kafka_topic_vitals_scored,
        key=row["device_id"].encode("utf-8"),
        value=db_row,
    )

    if db_row.get("overall_status") == "critical" or db_row.get("is_falling"):
        alert = build_alert(db_row)
        loop.run_until_complete(_persist_alert(session_maker, alert))
        log.info(
            "alert created device_id=%s patient_id=%s reason=%s",
            alert.get("device_id"),
            alert.get("patient_id"),
            alert.get("reason"),
        )
        ALERT_DELIVERY_ATTEMPTS.labels(topic=settings.kafka_topic_alerts).inc()
        try:
            future = producer.send(
                settings.kafka_topic_alerts,
                key=row["device_id"].encode("utf-8"),
                value=alert,
            )
            future.get(timeout=10)
        except Exception:
            ALERT_DELIVERY_FAILURES.labels(topic=settings.kafka_topic_alerts).inc()
            raise
        _severity = "critical" if "critical" in (
            alert.get("hr_status"), alert.get("spo2_status"), alert.get("temp_status")
        ) else "warning"
        ALERTS_EMITTED.labels(severity=_severity).inc()


async def _upsert_device(session_maker: Any, device_id: str) -> None:
    async with session_maker() as session:
        await repository.upsert_device(session, device_id)


async def _demographics_from_db(session_maker: Any, device_id: str) -> dict[str, Any]:
    async with session_maker() as session:
        return await repository.fetch_demographics_for_device(session, device_id)


async def _fetch_demographics_cached(session_maker: Any, device_id: str) -> dict[str, Any]:
    now = time.monotonic()
    hit = _demo_cache.get(device_id)
    if hit is not None and (now - hit[0]) < _DEMOGRAPHICS_CACHE_TTL_SEC:
        return hit[1]
    try:
        dem = await _demographics_from_db(session_maker, device_id)
    except Exception:
        log.exception("demographics fetch failed device_id=%s", device_id)
        dem = {"age": None, "gender": None, "gender_num": None}
    _demo_cache[device_id] = (now, dem)
    return dem


async def _persist_reading(session_maker: Any, db_row: dict[str, Any]) -> int:
    async with session_maker() as session:
        return await repository.insert_reading(session, db_row)


async def _persist_prediction(
    session_maker: Any,
    *,
    device_id: str,
    ts: Any,
    reading_id: int | None,
    model_name: str,
    model_version: str,
    horizon_minutes: int,
    risk_score: float | None,
    risk_level: int | None,
    probabilities: list[float] | None,
) -> None:
    async with session_maker() as session:
        await repository.insert_prediction(
            session,
            device_id=device_id,
            ts=ts,
            reading_id=reading_id,
            model_name=model_name,
            model_version=model_version,
            horizon_minutes=horizon_minutes,
            risk_score=risk_score,
            risk_level=risk_level,
            probabilities=probabilities,
        )


async def _persist_alert(session_maker: Any, alert: dict[str, Any]) -> None:
    async with session_maker() as session:
        await repository.insert_alert(session, alert)


async def _dispose() -> None:
    from d2.db.connection import dispose_engine
    await dispose_engine()


def _try_load_model(settings: Settings) -> Any:
    try:
        path = resolve_repo_relative_path(settings.model_checkpoint_path)
        if not path:
            log.warning("MLP model path empty — using threshold-only scoring")
            return None
        m = inference.load_model(path)
        log.info("MLP model loaded from %s", path)
        return m
    except (FileNotFoundError, NotImplementedError) as exc:
        log.warning("MLP model not available (%s) — using threshold-only scoring", exc)
        return None
    except Exception:
        log.exception("MLP model load failed — using threshold-only scoring")
        return None


def _try_load_lstm_model(settings: Settings) -> Any:
    raw = getattr(settings, "model_lstm_checkpoint_path", "") or ""
    path = resolve_repo_relative_path(raw.strip()) or ""
    if not path:
        return None
    try:
        m = inference.load_model(path)
        log.info("LSTM model loaded from %s (horizon=%d min)", path, m.horizon_min)
        return m
    except FileNotFoundError:
        log.info("LSTM checkpoint not found at %s — future-risk scoring disabled", path)
        return None
    except Exception:
        log.exception("LSTM model load failed — future-risk scoring disabled")
        return None


def _valid_row(row: dict[str, Any]) -> bool:
    if not row.get("device_id") or not row.get("ts"):
        return False
    has_any_signal = any(
        row.get(k) is not None for k in ("pulse", "blood_oxygen", "temperature")
    )
    return has_any_signal


def _to_int(x: Any) -> int | None:
    if x is None or x == "":
        return None
    try:
        return int(x)
    except (TypeError, ValueError):
        try:
            return int(float(x))
        except (TypeError, ValueError):
            return None


def _to_float(x: Any) -> float | None:
    if x is None or x == "":
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


if __name__ == "__main__":
    run_worker()
