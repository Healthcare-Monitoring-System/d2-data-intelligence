import asyncio
import sys
from collections import defaultdict, deque
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from d2.config import Settings

_influx_module = ModuleType("influxdb_client")
_influx_module.InfluxDBClient = object
_influx_module.Point = object
_influx_client_module = ModuleType("influxdb_client.client")
_influx_write_api_module = ModuleType("influxdb_client.client.write_api")
_influx_write_api_module.SYNCHRONOUS = object()
_influx_domain_module = ModuleType("influxdb_client.domain")
_influx_write_precision_module = ModuleType("influxdb_client.domain.write_precision")

class _WritePrecision:
    NS = "ns"

_influx_write_precision_module.WritePrecision = _WritePrecision

sys.modules.setdefault("influxdb_client", _influx_module)
sys.modules.setdefault("influxdb_client.client", _influx_client_module)
sys.modules.setdefault("influxdb_client.client.write_api", _influx_write_api_module)
sys.modules.setdefault("influxdb_client.domain", _influx_domain_module)
sys.modules.setdefault("influxdb_client.domain.write_precision", _influx_write_precision_module)

from d2.streaming import worker


def _make_message(payload):
    return SimpleNamespace(value=payload)


@pytest.fixture
def event_loop():
    loop = asyncio.new_event_loop()
    try:
        yield loop
    finally:
        loop.close()


def _base_settings():
    return Settings(
        kafka_topic_vitals_raw="vitals.raw",
        kafka_topic_vitals_scored="vitals.scored",
        kafka_topic_alerts="alerts",
        model_version="test-0",
    )


def _healthy_payload():
    return {
        "device_id": "dev-1",
        "pulse": 72,
        "blood_oxygen": 98.0,
        "temperature": 36.8,
        "timestamp": 1715123456,
        "IsFalling": False,
        "IsMoving": True,
    }


def _critical_payload():
    payload = _healthy_payload()
    payload["blood_oxygen"] = 85.0
    return payload


def test_worker_pipeline_normal_payload(event_loop):
    settings = _base_settings()
    history = defaultdict(lambda: deque(maxlen=4000))
    producer = MagicMock()
    session_maker = MagicMock()

    score = {
        "overall_status": "normal",
        "risk_level": 0,
        "risk_score": 0.05,
        "model_version": settings.model_version,
    }

    with patch.object(worker, "_upsert_device", AsyncMock()) as upsert_device, patch.object(
        worker, "_persist_prediction", AsyncMock()
    ) as persist_prediction, patch.object(worker, "_persist_alert", AsyncMock()) as persist_alert, patch.object(
        worker.inference, "score_window", return_value=score
    ):
        worker._process_one(
            _make_message(_healthy_payload()),
            history,
            model="mock-model",
            settings=settings,
            session_maker=session_maker,
            producer=producer,
            loop=event_loop,
            influx_writer=None,
            lstm_model=None,
        )

    upsert_device.assert_called_once_with(session_maker, "dev-1")
    persist_prediction.assert_called_once()
    persist_alert.assert_not_called()

    assert producer.send.call_count == 1
    args, kwargs = producer.send.call_args
    assert args[0] == settings.kafka_topic_vitals_scored
    assert kwargs["value"]["overall_status"] == "normal"


def test_worker_pipeline_critical_payload(event_loop):
    settings = _base_settings()
    history = defaultdict(lambda: deque(maxlen=4000))
    producer = MagicMock()
    session_maker = MagicMock()

    score = {
        "overall_status": "critical",
        "risk_level": 2,
        "risk_score": 0.95,
        "model_version": settings.model_version,
    }

    with patch.object(worker, "_upsert_device", AsyncMock()) as upsert_device, patch.object(
        worker, "_persist_prediction", AsyncMock()
    ) as persist_prediction, patch.object(worker, "_persist_alert", AsyncMock()) as persist_alert, patch.object(
        worker.inference, "score_window", return_value=score
    ):
        worker._process_one(
            _make_message(_critical_payload()),
            history,
            model="mock-model",
            settings=settings,
            session_maker=session_maker,
            producer=producer,
            loop=event_loop,
            influx_writer=None,
            lstm_model=None,
        )

    upsert_device.assert_called_once_with(session_maker, "dev-1")
    persist_prediction.assert_called_once()
    persist_alert.assert_called_once()

    assert producer.send.call_count == 2
    scored_call = producer.send.call_args_list[0]
    alert_call = producer.send.call_args_list[1]
    assert scored_call.args[0] == settings.kafka_topic_vitals_scored
    assert scored_call.kwargs["value"]["overall_status"] == "critical"
    assert alert_call.args[0] == settings.kafka_topic_alerts
    assert "reason" in alert_call.kwargs["value"]
