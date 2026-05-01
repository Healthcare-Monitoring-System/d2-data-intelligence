# How to run the full D2 stack — start to finish

This guide brings everything up on a fresh machine: dependencies, database, Kafka
worker, REST API. Follow each section in order.

If you only want to **read** the database (not run anything), see
[`DBEAVER_SETUP.md`](DBEAVER_SETUP.md). If you're the model-training member, see
[`CONNECT_TO_DATABASE.md`](CONNECT_TO_DATABASE.md) instead.

---

## What you'll have running at the end

```
D1 Aiven Kafka (topic: pulse-data)
        │
        ▼
  Worker process  (terminal 1)  ──▶  PostgreSQL (Supabase or other host)
                                     (vitals_readings, alerts, …)
                                            │
                                            ▼
  FastAPI server  (terminal 2)  ──▶  http://localhost:8000/docs
```

Everything talks over the public internet, so all you need locally is Python and
network access.

---

## 0. Prerequisites

- **Python 3.10 or newer** — check with `python --version`. (We tested on 3.13.)
- **Git** to clone the repo.
- A **terminal**: PowerShell, Git Bash, macOS Terminal, or Linux shell.
- The **Aiven Kafka SSL certs** (`ca.pem`, `service.cert`, `service.key`). They are **not** committed (gitignored). Copy them into **`infra/certs/`** before the worker can connect (see repo **`Kafka stream and database/D2_Group_Consumer/remote_access/certs/`** as a reference source).
- A **Postgres** database. The team uses **Supabase** (managed Postgres): get **host, port, user, password, database** from **Project Settings → Database** (prefer the **pooler** URI if direct `db.*.supabase.co` fails on your network).

---

## 1. Clone and enter the repo

```bash
git clone <repo-url>
cd medical_d2
```

---

## 2. Create a virtual environment and install dependencies

```bash
python -m venv .venv

# Activate (pick the line for your shell):
# Git Bash on Windows:    source .venv/Scripts/activate
# PowerShell on Windows:  .venv\Scripts\Activate.ps1
# macOS / Linux:          source .venv/bin/activate

python -m pip install -r requirements.txt
python -m pip install -e ".[dev]"
```

The `-e ".[dev]"` step installs this package in editable mode and adds dev tools
(pytest, pytest-asyncio, ruff). It also creates the `d2-worker` console script.

---

## 3. Drop the Aiven Kafka certs into `infra/certs/`

Get these three files (from D1 or from `D2_Group_Consumer/remote_access/certs/` in this repo as a template):

- `ca.pem`
- `service.cert`
- `service.key`

Place them at:

```
infra/certs/ca.pem
infra/certs/service.cert
infra/certs/service.key
```

`infra/certs/` is gitignored. Never commit private keys.

---

## 4. Create your `.env` file

Copy the template:

```bash
cp .env.example .env
```

Edit **repo-root** `.env` (the app loads it from the repo root, not from your shell cwd):

- **`DATABASE_URL`** — Supabase **URI** (pooler recommended). You may use `postgresql://…`; the app rewrites to **`postgresql+asyncpg://…`** for the API/worker.
- **`PG_SSL_REQUIRED=true`** — required for Supabase / managed TLS.
- Special characters in the password (`@`, `#`, …) must be **URL-encoded** inside the URI.

Example shape (fill in your real host, user, password):

```
DATABASE_URL=postgresql://postgres.<PROJECT_REF>:<PASSWORD>@<POOLER_HOST>:5432/postgres
PG_SSL_REQUIRED=true
```

Kafka defaults in `.env.example` point at the shared D1 Aiven cluster; adjust if you use another broker.

`.env` is gitignored.

---

## 5. Apply the database schema

Creates all tables from **`src/d2/db/migrations/0001_init.sql`** (idempotent `CREATE IF NOT EXISTS`).

```bash
set PYTHONPATH=src
python -m d2.db.migrations.run
```

(PowerShell: `$env:PYTHONPATH = "src"`.)

Expected output includes **applying `0001_init.sql`** and **migrations applied**.

You can also paste the same SQL into **Supabase → SQL Editor** if you prefer.

---

## 6. Start the REST API

In **terminal 1**, from **repo root**:

```bash
set PYTHONPATH=src
python -m uvicorn d2.api.app:app --host 0.0.0.0 --port 8000
```

Verify:

- http://localhost:8000/docs — Swagger
- http://localhost:8000/health — liveness
- http://localhost:8000/ready — **200** when DB is reachable; **503** + `db_unreachable` if `DATABASE_URL` / network / TLS is wrong

Leave this terminal running.

---

## 7. Start the Kafka worker

In **terminal 2** (repo root, **`PYTHONPATH=src`**):

```bash
python -m d2.streaming.worker
```

Expected output (after SSL handshake):

```
INFO d2.streaming.kafka_io creating Kafka consumer ...
INFO kafka.coordinator Successfully joined group d2-scoring-workers
...
```

Whenever D1 produces a vital reading, the worker normalizes, scores, **inserts** into **`vitals_readings`**, and may insert **`alerts`**.

**Only one** process should use the same **`KAFKA_CONSUMER_GROUP`** at a time, or commits can fail after a rebalance.

Leave this terminal running. Stop with **`Ctrl+C`**.

---

## 8. Verify data is flowing

With the worker running and D1 producing:

```bash
curl http://127.0.0.1:8000/api/patients
curl http://127.0.0.1:8000/api/devices
```

Legacy v1 examples (if enabled):

```bash
curl http://127.0.0.1:8000/v1/devices
curl http://127.0.0.1:8000/v1/devices/device_1/latest
```

Browse tables in DBeaver — [`DBEAVER_SETUP.md`](DBEAVER_SETUP.md).

---

## 9. Stop everything

**Ctrl+C** in each terminal. Managed **Supabase** and **Aiven** keep running in the cloud.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Worker: `FileNotFoundError` on SSL / `ca.pem` | Missing **`infra/certs/`** files | Copy the three PEM files; paths in `.env` resolve from **repo root** |
| `NoBrokersAvailable` | Certs or broker address wrong | Confirm **`KAFKA_SSL_*`** and bootstrap server |
| API `/ready` **503** | Bad `DATABASE_URL`, DNS, or TLS | Use pooler URI; **`PG_SSL_REQUIRED=true`**; URL-encode **`@`** in passwords |
| `CommitFailedError` on worker | Duplicate consumer same **group id** | Stop extra workers; or use a unique **`KAFKA_CONSUMER_GROUP`** for local tests |
| `Event loop is closed` (Python 3.13) | Missing **greenlet** | `pip install -r requirements.txt` |

---

## Quick command cheat-sheet

```bash
python -m pip install -r requirements.txt && python -m pip install -e ".[dev]"
set PYTHONPATH=src
python -m d2.db.migrations.run
python -m uvicorn d2.api.app:app --host 0.0.0.0 --port 8000
python -m d2.streaming.worker
python -m pytest -q
```
