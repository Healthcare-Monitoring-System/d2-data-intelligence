"""
Prometheus metrics for the API and streaming worker.
"""

from __future__ import annotations

from prometheus_client import Counter, Histogram

# API metrics
API_REQUESTS_TOTAL = Counter(
    "d2_api_requests_total",
    "Total HTTP requests received by the API.",
    labelnames=("method", "path"),
)

API_ERRORS_TOTAL = Counter(
    "d2_api_errors_total",
    "Total API responses with 5xx status codes.",
    labelnames=("method", "path", "status"),
)

API_RESPONSE_SECONDS = Histogram(
    "d2_api_response_seconds",
    "Time spent handling API requests.",
    labelnames=("method", "path"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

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

VITALS_RECEIVED = Counter(
    "d2_vitals_received_total",
    "Number of vitals messages accepted for processing.",
    labelnames=("topic",),
)

VITALS_REJECTED = Counter(
    "d2_vitals_rejected_total",
    "Number of vitals messages rejected as invalid.",
    labelnames=("topic", "reason"),
)

ALERTS_EMITTED = Counter(
    "d2_alerts_emitted_total",
    "Alerts written to Postgres + the alerts Kafka topic.",
    labelnames=("severity",),
)

ALERT_DELIVERY_ATTEMPTS = Counter(
    "d2_alert_delivery_attempts_total",
    "Attempts to deliver alerts to Kafka.",
    labelnames=("topic",),
)

ALERT_DELIVERY_FAILURES = Counter(
    "d2_alert_delivery_failures_total",
    "Failed attempts to deliver alerts to Kafka.",
    labelnames=("topic",),
)

ANOMALY_RESULTS = Counter(
    "d2_anomaly_results_total",
    "Number of anomaly scoring results produced by the model.",
    labelnames=("status",),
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

# Model-specific metrics (separate MLP vs LSTM)
D2_MODEL_PREDICTIONS_TOTAL = Counter(
    "d2_model_predictions_total",
    "Total number of model predictions generated (by model).",
    labelnames=("model",),
)

D2_MODEL_INFERENCE_SECONDS = Histogram(
    "d2_model_inference_seconds",
    "Time spent performing model inference (by model).",
    labelnames=("model",),
    buckets=(0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)

D2_MODEL_INFERENCE_FAILURES_TOTAL = Counter(
    "d2_model_inference_failures_total",
    "Number of model inference failures (by model).",
    labelnames=("model", "stage"),
)

ALERTS_DELIVERED = Counter(
    "d2_alerts_delivered_total",
    "Alerts successfully broadcast to Socket.IO clients.",
    labelnames=("severity",)
)

ALERTS_DELIVERY_FAILED = Counter(
    "d2_alerts_delivery_failed_total",
    "Alerts that failed to broadcast to Socket.IO clients.",
    labelnames=("severity",)
)

ALERTS_ACKNOWLEDGED = Counter(
    "d2_alerts_acknowledged_total",
    "Alerts explicitly acknowledged by a user via the API."
)