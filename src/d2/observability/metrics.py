"""
Prometheus metrics registration.

TODO (Observability / Member 5 — see docs/MEMBER_ROLES.md):
  - Define counters: scoring_requests_total, scoring_failures_total, kafka_messages_consumed_total.
  - Define histograms: scoring_latency_seconds, kafka_handler_seconds.
  - Expose registry on FastAPI /metrics and in stream worker HTTP sidecar or push gateway pattern.

Example pattern (implement when ready):
    from prometheus_client import Counter, Histogram
    SCORING_LATENCY = Histogram("d2_scoring_latency_seconds", "Time to score one window")
"""

from __future__ import annotations

# Placeholder: no-op until prometheus_client is wired in app startup.
