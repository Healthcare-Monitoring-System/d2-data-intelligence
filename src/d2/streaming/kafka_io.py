"""
Kafka producer/consumer factories.

SSL config follows the pattern from
`Kafka stream and database/D2_Group_Consumer/remote_access/consumer_cloud.py`,
which is what D1 already validated against the Aiven cluster. Cert paths come
from `Settings` (env-driven) — never hardcode credentials here.

Consumer is configured for **at-least-once** semantics: auto-commit is OFF,
the worker calls `consumer.commit()` only after a successful DB write.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from kafka import KafkaConsumer, KafkaProducer

from d2.config import Settings, resolve_repo_relative_path

log = logging.getLogger(__name__)


def _ssl_kwargs(settings: Settings) -> dict[str, Any]:
    if settings.kafka_security_protocol.upper() == "PLAINTEXT":
        return {"security_protocol": "PLAINTEXT"}
    kwargs: dict[str, Any] = {"security_protocol": settings.kafka_security_protocol}
    ca = resolve_repo_relative_path(settings.kafka_ssl_cafile)
    cert = resolve_repo_relative_path(settings.kafka_ssl_certfile)
    key = resolve_repo_relative_path(settings.kafka_ssl_keyfile)
    if settings.kafka_ssl_cafile and (not ca or not Path(ca).is_file()):
        log.warning(
            "Kafka SSL: CA file missing at resolved path %r (env KAFKA_SSL_CAFILE=%s). "
            "For Aiven inside Docker, mount host ./infra/certs to /app/infra/certs.",
            ca,
            settings.kafka_ssl_cafile,
        )
    if ca and Path(ca).is_file():
        kwargs["ssl_cafile"] = ca
    if cert and Path(cert).is_file():
        kwargs["ssl_certfile"] = cert
    if key and Path(key).is_file():
        kwargs["ssl_keyfile"] = key
    return kwargs


_API_VERSION = (3, 7, 0)  # match D1's reference consumer; skips the flaky auto-detect


def create_consumer(settings: Settings) -> KafkaConsumer:
    """Subscribe to the raw vitals topic. Manual offset commits."""
    log.info(
        "creating Kafka consumer bootstrap=%s topic=%s group=%s",
        settings.kafka_bootstrap_servers,
        settings.kafka_topic_vitals_raw,
        settings.kafka_consumer_group,
    )
    return KafkaConsumer(
        settings.kafka_topic_vitals_raw,
        bootstrap_servers=settings.kafka_bootstrap_servers.split(","),
        group_id=settings.kafka_consumer_group,
        value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        enable_auto_commit=False,
        auto_offset_reset="latest",
        # Timings aligned with D1's reference consumer (session_timeout default = 10 s).
        # kafka-python 2.3.1 + Kafka 3.x: keep session/heartbeat at broker defaults
        # so the JoinGroupRequest has 20 s headroom before it times out.
        # session_timeout_ms default = 10000 (broker default)
        # heartbeat_interval_ms default = 3000
        request_timeout_ms=30000,       # must be > session_timeout_ms (10 s default)
        max_poll_interval_ms=300000,    # 5 min — max time between poll() calls (ML inference)
        api_version=_API_VERSION,
        **_ssl_kwargs(settings),
    )


def create_producer(settings: Settings) -> KafkaProducer:
    """Producer used for vitals.scored and alerts. acks=all + retries for safety."""
    log.info("creating Kafka producer bootstrap=%s", settings.kafka_bootstrap_servers)
    return KafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap_servers.split(","),
        value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
        acks="all",
        linger_ms=20,
        retries=5,
        api_version=_API_VERSION,
        **_ssl_kwargs(settings),
    )
