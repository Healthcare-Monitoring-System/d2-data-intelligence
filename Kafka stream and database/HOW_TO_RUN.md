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
  Worker process  (terminal 1)  ──▶  DigitalOcean Postgres
                                     (vitals_readings, alerts)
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
- The **Aiven Kafka SSL certs** (`ca.pem`, `service.cert`, `service.key`). These come
  from the D1 device team. They are NOT in the git repo (gitignored). You need them
  in `infra/certs/` before the worker can connect.
- The **DigitalOcean Postgres password** (the `doadmin` user). Ask whoever set up
  the database.

---

## 1. Clone and enter the repo

```bash
git clone <repo-url>
cd d2-data-intelligence
git checkout Kafka-Stream-and-Database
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

Get these three files from D1 (or whoever has them):

- `ca.pem`
- `service.cert`
- `service.key`

Place them in the repo at:

```
infra/certs/ca.pem
infra/certs/service.cert
infra/certs/service.key
```

`infra/certs/` is gitignored, so the files stay local. Never commit private keys.

---

## 4. Create your `.env` file

Copy the template:

```bash
cp .env.example .env
```

Then open `.env` in any text editor and fill in **the database URL only**. Everything
else can stay at the defaults (which already point at D1's Aiven Kafka cluster).

```
DATABASE_URL=postgresql+asyncpg://doadmin:<PASSWORD>@d2-vitals-db-do-user-36533485-0.m.db.ondigitalocean.com:25060/defaultdb
PG_SSL_REQUIRED=true
```

Replace `<PASSWORD>` with the real password you got from the DB owner. Note the
prefix is `postgresql+asyncpg://` (not just `postgresql://`) — that tells SQLAlchemy
to use the async driver.

`.env` is gitignored, so the password stays on your machine.

---

## 5. Apply the database schema

This creates the two tables (`vitals_readings`, `alerts`) and their indexes. It's
idempotent — running it twice is harmless.

```bash
python -m d2.db.migrations.run
```

Expected output:
```
INFO connecting to postgresql://doadmin:***@d2-vitals-db-...
INFO applying 0001_init.sql
INFO migrations applied: 1
```

---

## 6. Start the REST API

In **terminal 1**:

```bash
python -m uvicorn d2.api.app:app --port 8000
```

Verify it works by opening these URLs in your browser:

- http://localhost:8000/docs — interactive Swagger UI
- http://localhost:8000/health — should return `{"status":"ok",...}`
- http://localhost:8000/ready — should return `{"status":"ok",...}` (if it returns
  `db_unreachable`, your `.env` `DATABASE_URL` is wrong)

Leave this terminal running.

---

## 7. Start the Kafka worker

In **terminal 2** (open a new one):

```bash
python -m d2.streaming.worker
```

Expected output (takes ~10 seconds to fully connect):
```
INFO d2.streaming.kafka_io creating Kafka consumer ...
INFO kafka.coordinator Successfully joined group d2-scoring-workers
INFO kafka.consumer.fetcher Resetting offset for partition ... to offset NNNNN
INFO __main__ worker started; waiting for messages on pulse-data
```

Now whenever D1 produces a vital reading, the worker:
1. Pulls it from Kafka.
2. Normalizes the field names.
3. Computes thresholds (heart-rate / SpO2 / temperature status).
4. Inserts a row in `vitals_readings`.
5. If the status is `critical` or there's a fall, inserts a row in `alerts`.

Leave this terminal running too. To stop, press `Ctrl+C` — it'll finish the current
message and exit cleanly.

---

## 8. Verify data is flowing

After ~30 seconds with both terminals running, hit the API:

```bash
# How many devices have we seen?
curl http://localhost:8000/v1/devices

# What's the latest reading from device_1?
curl http://localhost:8000/v1/devices/device_1/latest

# Last 5 minutes of history
curl 'http://localhost:8000/v1/devices/device_1/history?minutes=5'

# Dashboard counts (how many devices in each status bucket)
curl 'http://localhost:8000/v1/dashboard/summary?minutes=15'

# Recent alerts
curl http://localhost:8000/v1/alerts
```

If all of these return JSON with non-empty data, the full pipeline is working.

You can also browse the tables directly with DBeaver — see
[`DBEAVER_SETUP.md`](DBEAVER_SETUP.md).

---

## 9. Stop everything

In each terminal, press `Ctrl+C`. The worker waits for the current message to finish
(usually <1 second) before exiting. The API stops immediately. Neither leaves
anything dangling — your DigitalOcean Postgres and Aiven Kafka are managed
externally and stay up.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `python -m d2.streaming.worker` crashes with `NoBrokersAvailable` | Cert files missing or wrong path | Confirm `infra/certs/{ca.pem, service.cert, service.key}` exist; check `.env` paths match |
| `ssl.SSLCertVerificationError` | One of the cert files is corrupted or expired | Re-fetch fresh certs from D1 |
| API returns `503 db_unreachable` on `/ready` | `DATABASE_URL` wrong, password rotated, or IP not in trusted sources | Re-check `.env`, ask DB owner for current password |
| Worker logs `Successfully joined group` but DB stays empty | D1's producer is paused — no new messages on `pulse-data` | Ask D1 to resume; or test with offset replay (see worker source for the seek pattern) |
| `Event loop is closed` errors after a message | You're on Python 3.13 without `greenlet` installed | Re-run step 2 (`pip install -r requirements.txt` includes greenlet) |
| Tests fail | Stale bytecode | Run `find . -name __pycache__ -type d -exec rm -rf {} +` then `python -m pytest tests/unit -q` |

---

## Quick command cheat-sheet

```bash
# install deps
python -m pip install -r requirements.txt && python -m pip install -e ".[dev]"

# apply schema
python -m d2.db.migrations.run

# run API (terminal 1)
python -m uvicorn d2.api.app:app --port 8000

# run worker (terminal 2)
python -m d2.streaming.worker

# run tests
python -m pytest tests/unit -q
```
