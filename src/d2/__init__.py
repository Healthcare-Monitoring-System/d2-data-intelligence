"""
D2 — Data & Intelligence package for the healthcare monitoring system.

Submodules:
  - features:  rolling vitals, thresholds — shared train + online scoring
  - models:    PyTorch training and inference
  - streaming: Kafka producers/consumers
  - api:       REST (FastAPI) for D3 and internal callers
  - db:        PostgreSQL access patterns and schema notes

Branch workflow: see docs/CONTRIBUTING.md. Each member works in feature/* branches and opens PRs to main.
"""

__version__ = "0.1.0"
