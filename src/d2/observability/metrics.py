"""
Prometheus metrics for the streaming worker (and, later, the API).

The API doesn't expose `/metrics` yet. For now the worker just records into the
default registry; a future sidecar or `prometheus_client.start_http_server`
call can publish them.
"""

from __future__ import annotations

from prometheus_client import Counter, Histogram

MESSAGES_PROCESSED = Counter(
    "d2_kafka_messages_processed_total",
    "Number of D1 vitals messages successfully scored and persisted.",
    labelnames=("topic",),
)

MESSAGES_FAILED = Counter(
    "d2_kafka_messages_failed_total",
    "Number of D1 vitals messages that errored during processing.",
    labelnames=("topic", "stage"),
)

ALERTS_EMITTED = Counter(
    "d2_alerts_emitted_total",
    "Alerts written to Postgres + the alerts Kafka topic.",
    labelnames=("severity",),
)

PROCESSING_SECONDS = Histogram(
    "d2_processing_seconds",
    "End-to-end time to handle one D1 message (parse -> features -> score -> persist -> publish).",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

ML_PREDICTIONS_TOTAL = Counter(
    "ml_predictions_total",
    "Total number of ML predictions generated"
)

ML_RISK_LEVEL_CHANGES = Counter(
    "ml_risk_level_changes_total",
    "Risk level transitions",
    ["from_level", "to_level"]
)

ML_INFERENCE_SECONDS = Histogram(
    "ml_inference_seconds",
    "Time spent performing ML inference"
)