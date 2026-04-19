"""
Low-level Kafka producer/consumer helpers.

TODO (Streaming track):
  1) Producer: publish validated messages to vitals.scored or alerts topics.
  2) Consumer: subscribe to vitals.raw; deserialize JSON; call feature + inference pipeline.
  3) Handle retries, commit offsets after successful DB write + outbound publish (idempotency keys).
  4) Add metrics: messages_in, lag, processing_seconds (Prometheus counters/histograms).

Security (with D4):
  - Use SASL_SSL or mTLS as required; credentials from environment / Vault — never hardcode.
"""

from __future__ import annotations

from typing import Any


def create_consumer(settings: Any) -> Any:
    """Return a configured kafka-python KafkaConsumer (or aiokafka)."""
    raise NotImplementedError("Implement create_consumer using d2.config.get_settings()")


def create_producer(settings: Any) -> Any:
    """Return a configured KafkaProducer."""
    raise NotImplementedError("Implement create_producer")
