"""
Feature engineering for vitals — MUST stay in sync between:
  - offline training / notebooks
  - Kafka streaming worker
  - REST scoring API

Export public callables here when stable (e.g. from .vitals_window import build_feature_row).
"""
