# Connect to D2's database — guide for the model-training member

You're the team member training/running the ML model. Your job is to:

1. **Read** raw vital readings out of D2's PostgreSQL database.
2. **Score** them with your model.
3. **Send** the scored output directly to D3 (the frontend team).

You'll connect to the database directly with SQL. No HTTP API required.

D2 persists to **PostgreSQL**. The team's default deployment uses **Supabase** (hosted Postgres): same protocols as any Postgres client.

---

## Step 1 — Get connection details

**Supabase (typical)**

1. Open **Supabase → Project Settings → Database**.
2. Copy the **connection string / URI**, or note **host**, **port**, **database** (`postgres` by default), **user**, and **password**.
3. For server-style clients, prefer the **connection pooler** host (often `<region>.pooler.supabase.com`) if you hit DNS or IPv4 issues on **direct** `db.<project-ref>.supabase.co` (**IPv6-only** in some regions).
4. Passwords belong in secrets — **don't** paste them into GitHub, Discord, or public chat.

---

## Step 2 — Install the Python packages

In your project's terminal (or virtual environment), install:

```bash
pip install sqlalchemy psycopg2-binary
```

That's it — `sqlalchemy` is the database client, `psycopg2-binary` is the PostgreSQL driver. No other dependencies needed.

---

## Step 3 — Build your connection URL

Use the URI from Supabase (**session pooler** is a good default for interactive clients) and enforce TLS:

```
postgresql://postgres.<YOUR_PROJECT_REF>:<PASSWORD>@aws-0-<REGION>.pooler.supabase.com:5432/postgres?sslmode=require
```

Important details:

| Topic | Notes |
|--------|--------|
| **`@` in passwords** | In a URL you must encode each `@` as `%40`, or rotate to a password without `@`. |
| **User for pooler** | Often **`postgres.<project-ref>`** (see Supabase docs for your connection mode). |
| **TLS** | Use **`?sslmode=require`** (or equivalent for your driver). Managed hosts reject non-SSL connects. |

**Best practice — keep the password in an environment variable, not your code:**

```bash
export DATABASE_URL="postgresql://postgres.<REF>:PASSWORD@YOUR_POOLER_HOST:5432/postgres?sslmode=require"
```

(On Windows PowerShell use `$env:DATABASE_URL = "..."`.)

The D2 **API and worker** use **`asyncpg`** via SQLAlchemy; they read **`DATABASE_URL`** from the **repo-root** `.env` and set **`PG_SSL_REQUIRED=true`** for Supabase. For **psycopg2** scripts, keep **`sslmode=require`** in the URL as above.

---

## Step 4 — Test the connection

Make a tiny script `test_connection.py`:

```python
import os
from sqlalchemy import create_engine, text

DATABASE_URL = os.environ["DATABASE_URL"]
engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    result = conn.execute(text("SELECT COUNT(*) FROM vitals_readings"))
    print(f"rows in vitals_readings: {result.scalar()}")
```

Run it:

```bash
python test_connection.py
```

You should see a row count (possibly `0` if the worker has not written yet). If you don't, see [Troubleshooting](#troubleshooting) at the bottom.

---

## Step 5 — Understand the data

The main hot table for streaming is **`vitals_readings`**. One row per message per device (rate depends on D1). Core columns:

| Column | Type | Meaning |
|---|---|---|
| `id` | `BIGSERIAL` | Auto-incrementing PK |
| `device_id` | `TEXT` | E.g. `"device_1"` |
| `ts` | `TIMESTAMPTZ` | When the reading was taken (UTC) |
| `pulse` | `INTEGER` | Heart rate, bpm. **`0` means no finger on sensor** |
| `blood_oxygen` | `REAL` | SpO2 %. **`0.0` means no finger on sensor** |
| `temperature` | `REAL` | °C. **~33-34 means probe off body** |
| `is_falling` | `BOOLEAN` | Fall detected by the device's IMU |
| `is_moving` | `BOOLEAN` | Movement detected |
| `contact_ok` | `BOOLEAN` | **`true`** = real reading; **`false`** = no contact (use this to filter junk) |
| `hr_status` | `TEXT` | `normal` / `warning` / `critical` / `null` |
| `spo2_status` | `TEXT` | Same |
| `temp_status` | `TEXT` | Same |
| `overall_status` | `TEXT` | Worst of the three |
| `risk_score` | `REAL` | Model / threshold output when present |
| `model_version` | `TEXT` | Version label of whatever scored the row |

The full schema also includes **`patients`**, **`devices`**, **`alerts`**, etc. — see `src/d2/db/migrations/0001_init.sql`.

> ⚠️ **Two important rules from D1's hardware spec** — your model needs to handle these:
>
> 1. When the patient takes their finger off the sensor, `pulse` and `blood_oxygen`
>    drop to `0`. These are not real readings of "0 bpm" — they're "no signal." The
>    `contact_ok` column is `false` for these rows. **Easiest fix:** filter
>    `WHERE contact_ok = true` in your queries.
>
> 2. When the temperature probe is off the body, it reads ambient room temperature
>    (~33-34°C). The `temp_status` column will already say `"critical"` for these.
>    Decide if your model should ignore them or learn from them.

---

## Step 6 — Read data for your model

Three query patterns you'll use most. Adapt to your needs.

### 6a. Get every device that has data

```python
with engine.connect() as conn:
    rows = conn.execute(text("""
        SELECT device_id,
               COUNT(*) AS readings,
               MAX(ts) AS last_seen
        FROM vitals_readings
        GROUP BY device_id
        ORDER BY last_seen DESC
    """)).mappings().all()

for row in rows:
    print(dict(row))
```

### 6b. Get the latest N seconds for one device (windowed input)

Most ML models want a window of recent readings (last 60 sec, last 5 min, etc.):

```python
DEVICE_ID = "device_1"
WINDOW_SECONDS = 60

with engine.connect() as conn:
    rows = conn.execute(text("""
        SELECT ts, pulse, blood_oxygen, temperature, is_falling, is_moving
        FROM vitals_readings
        WHERE device_id = :device_id
          AND contact_ok = true
          AND ts >= NOW() - make_interval(secs => :window)
        ORDER BY ts ASC
    """), {"device_id": DEVICE_ID, "window": WINDOW_SECONDS}).mappings().all()

print(f"got {len(rows)} good readings in the last {WINDOW_SECONDS}s")
```

### 6c. Continuously poll for new readings (live scoring loop)

For real-time scoring, keep track of the last `id` you saw and ask for newer ones:

```python
import time

last_id = 0
while True:
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT id, device_id, ts, pulse, blood_oxygen, temperature,
                   is_falling, is_moving, contact_ok
            FROM vitals_readings
            WHERE id > :last_id
            ORDER BY id ASC
            LIMIT 100
        """), {"last_id": last_id}).mappings().all()

    for row in rows:
        if row["contact_ok"]:
            score = my_model.predict(row)   # <-- your scoring code
            send_to_d3(row, score)          # <-- step 7 below
        last_id = row["id"]

    time.sleep(1)   # poll once a second
```

---

## Step 7 — Send your model's output to D3

When you have a score, **POST it directly to D3's API**. Don't write back into D2's
database — D2 is read-only for you.

You need to ask the **frontend team** for:

- Their base URL (something like `http://localhost:3001/api` for local, or a deployed URL)
- The exact endpoint path (likely `POST /api/scored-vitals` or similar — they'll confirm)
- The JSON shape they want
- Any auth header (probably a JWT — they'll tell you)

Minimal example:

```python
import requests

D3_BASE_URL = "https://ask-the-frontend-team.example.com"

def send_to_d3(reading: dict, score: float) -> None:
    payload = {
        "device_id":     reading["device_id"],
        "ts":            reading["ts"].isoformat(),
        "risk_score":    score,
        "model_version": "v1.0",
    }
    response = requests.post(f"{D3_BASE_URL}/api/scored-vitals", json=payload)
    response.raise_for_status()
```

---

## Troubleshooting

| Error you see | What's wrong | Fix |
|---|---|---|
| `SSL connection is required` | URL missing TLS | Add **`?sslmode=require`** (psycopg2) |
| `FATAL: password authentication failed` | Wrong password/user for pool mode | Reset DB password in Supabase; paste URI exactly; URL-encode `@` in password |
| `could not translate host name` / `getaddrinfo failed` | DNS / IPv6 | Use **pooler** hostname from Supabase; check VPN/network |
| `timeout expired` | Firewall / network | Supabase allows cloud access; try different network |
| `KeyError: 'DATABASE_URL'` | Env not set | `export DATABASE_URL=...` then re-run |
| Query returns 0 rows | Filters too tight, or worker idle | Loosen `WHERE`; confirm **`python -m d2.streaming.worker`** is running and D1 is producing |
| `No module named 'psycopg2'` | Driver not installed | `pip install psycopg2-binary` |

---

## Quick reference

- **Connection:** copy **URI** from Supabase (pooler recommended); use **`sslmode=require`** for sync clients; D2 app uses **`.env`** + **`PG_SSL_REQUIRED=true`**.
- **Table you read first:** `vitals_readings`
- **Filter junk with:** `WHERE contact_ok = true`
- **Don't write back to D2.** Send your output to D3 over HTTP.
