# Kafka stream and database

This folder is the docs / reference area for the **streaming + persistence** half of D2.
The actual Python implementation **lives under `src/d2/`** at the repo root — moving it
here would break the `d2` package layout that imports/tests rely on.

What's in this folder:

- `D1_Outputs/` — screenshots and notes from the D1 device team (the producer side).
- `D2_DATA_INTELLIGENCE_INTEGRATION.md` — the integration spec D1 shared with us.
- `D2_Group_Consumer/` — the example consumer D1 gave us as a starting point. Not
  imported anywhere; kept for reference. The real consumer lives in
  `src/d2/streaming/kafka_io.py`.

---

## Live data path

```
D1 device  ─▶  Aiven Kafka (topic: pulse-data)
               │
               ▼
            Worker  ─ src/d2/streaming/worker.py
               │
               ├─ normalize() ............ pulse → heart_rate, blood_oxygen → spo2,
               │                           accel/gyro dropped (per Output_instructions.txt)
               ├─ build_feature_row() .... src/d2/features/vitals_window.py
               ├─ score_window() ......... src/d2/models/inference.py (graceful fallback to
               │                           threshold-only when checkpoint isn't available)
               ├─ insert_reading() ....... src/d2/db/repository.py     ──▶ Postgres vitals_readings
               ├─ produce ─▶ vitals.scored topic
               └─ if critical ─▶ insert_alert() + produce ─▶ alerts topic

            FastAPI ─ src/d2/api/app.py
               │
               └─ reads Postgres ──▶ D3 dashboard (REST)
```

D1's payload after their schema change (offsets ~14000+ on `pulse-data`):

```json
{
  "timestamp":    1777191011.89,
  "device_id":    "device_1",
  "pulse":        78,
  "blood_oxygen": 93.74,
  "temperature":  33.88,
  "accel": {"x": 1168, "y": -288, "z": 14700},
  "gyro":  {"x": -288, "y": -554, "z": -132},
  "IsFalling":    false,
  "IsMoving":     false
}
```

Per `D1_Outputs/Output_instructions.txt`:
- `pulse = 0` or `blood_oxygen = 0` → finger not on sensor (the row is still stored, but `contact_ok = false`).
- `temperature ≈ 33.88` → probe off body / ambient reading.
- `accel`/`gyro` are *not* persisted — fall/movement is already encoded by `IsFalling`/`IsMoving`.

---

## Code locations (where everything actually lives)

### Kafka streaming worker
- `src/d2/streaming/kafka_io.py` — SSL-aware consumer + producer factories; **Kafka TLS paths resolve from repo root** (see `.env`).
- `src/d2/streaming/worker.py` — main loop: consume → normalize → features → score → DB → produce.
- `src/d2/observability/metrics.py` — Prometheus counters/histograms used by the worker.

### Postgres + REST API
- `src/d2/db/connection.py` — async SQLAlchemy engine + sessionmaker (asyncpg, optional TLS via `PG_SSL_REQUIRED`).
- `src/d2/db/repository.py` — inserts/queries for vitals, alerts, patients, devices, etc.
- `src/d2/db/migrations/0001_init.sql` — full initial schema (domain tables + `vitals_readings` + `alerts` + …).
- `src/d2/db/migrations/run.py` — minimal SQL migration runner (`python -m d2.db.migrations.run`).
- `src/d2/api/app.py` — FastAPI factory.
- `src/d2/api/routes/` — health, vitals, patients, devices, alerts, reports, etc.

### Shared / config
- `src/d2/config.py` — env-driven `Settings` (DB, Kafka, ML); **`.env` loaded from repo root**; normalizes `postgresql://` → asyncpg for the API.
- `.env.example` — every env var with safe defaults; copy to `.env` for local dev.
- `infra/certs/` — Aiven Kafka mTLS certs (gitignored).

### Doc kept in sync with code
- `docs/INTEGRATION_D3.md` — the live REST contract D3 reads.

---

## Run it locally

Prerequisites: Python 3.10+, a **Postgres** URL (**Supabase** works well: pooler + `PG_SSL_REQUIRED=true`), and access to the Aiven Kafka cluster (certs in **`infra/certs/`**).

```bash
# 1. Install deps
python -m pip install -r requirements.txt
python -m pip install -e ".[dev]"

# 2. Configure
cp .env.example .env
# edit repo-root .env — DATABASE_URL, PG_SSL_REQUIRED, Kafka SSL paths

# 3. Apply schema (idempotent)
set PYTHONPATH=src
python -m d2.db.migrations.run

# 4. Start the API
python -m uvicorn d2.api.app:app --host 0.0.0.0 --port 8000
# open http://localhost:8000/docs

# 5. Start the worker (separate terminal, same PYTHONPATH)
python -m d2.streaming.worker
```

Kafka topics the worker writes to (`vitals.scored`, `alerts`) are created on the
Aiven cluster by D1. Retention on the Aiven free tier is capped, so:
- `vitals.scored` — 1 day
- `alerts` — 3 days

Without those topics the worker still consumes + persists fine; only the secondary
publish is skipped.

---

## Other docs in this folder

- `HOW_TO_RUN.md` — full step-by-step to bring the API + worker + DB up from scratch.
- `CONNECT_TO_DATABASE.md` — read vitals from Postgres (Supabase) for ML / analytics.
- `DBEAVER_SETUP.md` — point-and-click DB browser setup for anyone on the team.
