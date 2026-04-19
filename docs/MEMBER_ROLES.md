# D2 subgroup — member responsibilities (5 people)

This document maps **who owns what** in this repository, **which paths to work in**, and **how roles connect**. All five people are **peers**; coordination with D1 / D3 / D4 and contract updates are **shared duties** (see bottom), not a single “lead” role.

**Branching:** use `feature/<area>-<short-description>` and open PRs to `main` — see [CONTRIBUTING.md](CONTRIBUTING.md).

**Shared contracts (everyone reads):**

- [INTEGRATION_D3.md](INTEGRATION_D3.md) — JSON shapes and enums D3 expects from D2 (**Member 4** keeps this aligned with `schemas.py`; anyone who changes a public field updates the doc in the same PR).
- [ARCHITECTURE.md](ARCHITECTURE.md) — how D2 fits in the full system.
- `src/d2/config.py` — environment-driven settings (Kafka topic names, DB URL, model path). If you add env vars, document them in `.env.example` and mention D4 if secrets or cluster config are involved.

**Shared with other subgroups (whole D2):**

- Agree once on **topic names**, **patient/device ID fields**, and **demo order** with D1/D3/D4; capture decisions in `docs/INTEGRATION_D3.md` or `docs/ARCHITECTURE.md`.
- Use a **rotation** or a standing 15‑min weekly sync so nobody is the only contact point — optional: track “point person this week” in your chat, not in code.

---

## Member 1 — Features & data pipeline (rolling vitals, thresholds)

**Purpose:** One **canonical definition** of how raw vitals become features and rule-based status (normal / warning / critical, trends). Training notebooks and **live** scoring must import this — no duplicated math in three places.

**Primary responsibilities**

- Implement **`src/d2/features/vitals_window.py`**: windowing, rolling stats, trend labels, alignment with processed training tables under **`data/processed/`** (when CSV/parquet exists).
- Maintain or move **dataset build** logic under **`scripts/`** (e.g. `scripts/build_training_dataset.py`) so `data/processed/` artifacts are reproducible.
- Add **unit tests** in **`tests/unit/`** for known synthetic windows (e.g. “SpO2 drop → warning”).
- Document column meanings for ML in **`notebooks/`** or a short **`data/README.md`** note — but **production logic lives under `src/d2/features/`**.

**Key paths**

| Path | Role |
|------|------|
| `src/d2/features/` | Feature code (import from ML, API, worker) |
| `src/d2/features/vitals_window.py` | Main implementation target |
| `scripts/` | Offline dataset generation |
| `data/raw/`, `data/processed/` | Inputs/outputs (large files usually gitignored) |
| `configs/` | Optional YAML for window sizes / thresholds |
| `tests/unit/` | Tests for feature functions |

**Coordinates with:** Member 2 (feature tensor shape), Member 3 (worker calls same functions), Member 4 (API may call for sync scoring).

---

## Member 2 — ML — PyTorch (anomaly + risk)

**Purpose:** Train, evaluate, and **export** models that consume the feature vector from Member 1’s module. Provide a stable **inference** entry used by the API and/or Kafka worker.

**Primary responsibilities**

- Implement **`src/d2/models/train.py`**: loading `data/processed/`, correct **grouped splits** (by patient/stay, not random rows), metrics, checkpoint export under **`checkpoints/`** (gitignored — store artifacts elsewhere for real deploys).
- Implement **`src/d2/models/inference.py`**: load checkpoint, `score_window(...)`, return dict aligned with D3 needs (scores, optional probabilities, `model_version`).
- Use **`configs/`** for hyperparameters and experiment IDs when you add them.
- Optional: **`notebooks/`** for EDA — promote stable code into `src/d2/models/` and `src/d2/features/`.

**Key paths**

| Path | Role |
|------|------|
| `src/d2/models/train.py` | Training CLI / entry |
| `src/d2/models/inference.py` | Load model + score |
| `src/d2/models/` | Additional modules (e.g. `model.py`, losses) |
| `data/processed/` | Training tables |
| `configs/` | Training YAML/JSON |
| `checkpoints/` | Saved weights (local; not committed) |

**Coordinates with:** Member 1 (input features), Member 3 / Member 4 (who calls `inference` — async worker vs sync API).

---

## Member 3 — Streaming — Kafka worker

**Purpose:** **Live path**: consume raw vitals, validate, build features, run inference, persist, publish enriched events and alerts.

**Primary responsibilities**

- Implement **`src/d2/streaming/kafka_io.py`**: consumer/producer setup, serializers, error handling, optional SASL/TLS per D4.
- Implement **`src/d2/streaming/worker.py`**: main loop — consume `vitals.raw` (topic names from **`src/d2/config.py`**), call `d2.features` + `d2.models.inference`, write via **`src/d2/db/repository.py`**, produce to `vitals.scored` / `alerts`.
- Emit **structured logs**; wire **Prometheus counters/histograms** via **`src/d2/observability/metrics.py`** (Member 5 can help with naming/conventions).
- Later: **`infra/docker/`** Dockerfile for the worker image (with D4 on K8s manifests).

**Key paths**

| Path | Role |
|------|------|
| `src/d2/streaming/worker.py` | Long-running process |
| `src/d2/streaming/kafka_io.py` | Kafka client helpers |
| `src/d2/config.py` | `KAFKA_*` settings |
| `src/d2/db/repository.py` | Persist scores / raw events |
| `infra/docker/README.md` | How to run worker in containers locally |
| `tests/integration/` | E2E tests when Kafka + DB are available |

**Coordinates with:** D1 (payload shape), Member 1 / Member 2 (calls), Member 4 (DB writes must match schema), D4 (Kafka security, deploy).

---

## Member 4 — API + database (D3-facing REST, Postgres)

**Purpose:** **HTTP interface** for D3: ingest (optional sync path), latest vitals + scores, history, doctor/patient summaries. **PostgreSQL** schema and data access for dashboards and audit. **Primary editor** for the D3 contract doc alongside code.

**Primary responsibilities**

- Flesh out **`src/d2/api/routes/vitals.py`** and add routes as needed; register in **`src/d2/api/app.py`** if you split routers.
- Define Pydantic DTOs in **`src/d2/api/schemas.py`** to match **`docs/INTEGRATION_D3.md`** — **update the doc in the same PR** when JSON changes.
- Implement auth dependencies in **`src/d2/api/deps.py`** when D4 provides Keycloak (JWT validate, scopes).
- Implement **`src/d2/db/connection.py`** (engine/session) and **`src/d2/db/repository.py`** (inserts/queries); add real migrations under **`src/d2/db/migrations/`** (see migrations README).
- Extend **`tests/unit/`** (route tests with `TestClient`) and **`tests/integration/`** when DB is up.

**Key paths**

| Path | Role |
|------|------|
| `src/d2/api/app.py` | FastAPI app factory |
| `src/d2/api/routes/health.py` | Liveness/readiness (extend with DB/Kafka checks) |
| `src/d2/api/routes/vitals.py` | Vitals/score/history/summary endpoints |
| `src/d2/api/schemas.py` | Request/response models |
| `src/d2/api/deps.py` | Settings, DB session, auth |
| `src/d2/db/` | DB engine, repository, migrations |
| `docs/INTEGRATION_D3.md` | Contract text + examples (keep in sync with `schemas.py`) |
| `tests/unit/test_health.py` | Pattern for more API tests |

**Coordinates with:** D3 (OpenAPI + field names), Member 3 (same DB schema for worker writes), D4 (ingress, TLS, OAuth2).

---

## Member 5 — Observability, CI & integration tests

**Purpose:** Make D2 **measurable and repeatable**: pipelines stay green, metrics exist for demos and ops, and (when infra is ready) an automated path proves vitals → score → API.

**Primary responsibilities**

- Maintain **`.github/workflows/ci.yml`**: Python version, install, `pytest`, optional lint job.
- Implement **`src/d2/observability/metrics.py`** and register **`/metrics`** on the FastAPI app when agreed with D4/Grafana.
- Grow **`tests/integration/`** (Docker Compose or testcontainers: Kafka + Postgres + API/worker smoke).
- Keep **`README.md`** commands accurate when default ports or env vars change (small PRs; others can still edit).
- Help the subgroup agree on **metric names** and **log fields** so D4 dashboards stay consistent.

**Key paths**

| Path | Role |
|------|------|
| `.github/workflows/ci.yml` | CI |
| `src/d2/observability/metrics.py` | Prometheus instrumentation |
| `tests/integration/` | E2E / stack tests |
| `README.md` | Run/test instructions (co-maintain) |

**Coordinates with:** Member 3 (worker metrics), Member 4 (API `/metrics`, readiness checks), D4 (Grafana boards, log aggregation).

---

## Quick reference — “if you touch this file, ping who”

| File / area | Typical owner |
|-------------|----------------|
| `docs/INTEGRATION_D3.md` | **Member 4** (API); **author of any PR** that changes public JSON must update this file |
| `src/d2/config.py` | Whoever adds the variable; **call out in PR** for reviewers |
| `src/d2/features/**` | Member 1 |
| `src/d2/models/**` | Member 2 |
| `src/d2/streaming/**` | Member 3 |
| `src/d2/api/**` | Member 4 |
| `src/d2/db/**` | Member 4 (schema); Member 3 (worker writes — stay aligned) |
| `src/d2/observability/**` | Member 5 |
| `scripts/`, `data/` | Member 1 |
| `infra/` | Member 3 / Member 4 + **D4** |
| `.github/workflows/ci.yml` | Member 5 |

---

## Definition of “D2 done” for the course / product demo

End-to-end: **raw vital** (D1 or simulator) → **Kafka** → **worker** scores → **Postgres** row → **GET** from API → **D3** shows reading + alert; **metrics** visible; **contracts** documented in `docs/INTEGRATION_D3.md`.

If one person is blocked, use the table above to see **who to pair with** for a same-day unblock.
