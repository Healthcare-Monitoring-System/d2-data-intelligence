# D2 architecture (target)

This document is the **high-level blueprint**. Update it as implementation lands.

**Visual overview:** see the diagram in the root [README.md](../README.md) (section *System architecture*) or [images/d2-system-architecture.png](images/d2-system-architecture.png).

## Data flow

1. **D1** publishes raw readings → **Kafka** topic `vitals.raw` (name configurable).
2. **D2 stream worker** consumes, validates, builds features, runs **PyTorch** inference, writes to **PostgreSQL**, publishes `vitals.scored` / `alerts`.
3. **D2 API** serves REST for **D3** (latest vitals, history, summaries) and may optionally trigger synchronous scoring for demos.
4. **D4** provides Keycloak, Vault, Kubernetes, Prometheus/Grafana — D2 consumes those integrations; do not fork security logic without alignment.

## Batch / hybrid path

- Scheduled jobs read from Postgres or `data/processed/` to retrain models and write new **model_version** artifacts.
- Optional Flink/Spark jobs can be added later; document if you introduce them.

## Repository layout

See `docs/REPOSITORY_STRUCTURE.md` for folder-by-folder responsibilities.
