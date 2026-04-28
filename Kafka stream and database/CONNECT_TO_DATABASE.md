# Connect to D2's database — guide for the model-training member

You're the team member training/running the ML model. Your job is to:

1. **Read** raw vital readings out of D2's PostgreSQL database.
2. **Score** them with your model.
3. **Send** the scored output directly to D3 (the frontend team).

You'll connect to the database directly with SQL. No HTTP API required.

---

## Step 1 — Get the database password

The DB password is held by the person who set up the DigitalOcean Postgres
(the D2 database owner). Ask them on a private channel — **don't put it in
GitHub, Discord, or any shared chat**.

You'll need it for Step 3.

---

## Step 2 — Install the Python packages

In your project's terminal (or virtual environment), install:

```bash
pip install sqlalchemy psycopg2-binary
```

That's it — `sqlalchemy` is the database client, `psycopg2-binary` is the
PostgreSQL driver. No other dependencies needed.

---

## Step 3 — Build your connection URL

Start with this template and **paste your password where it says `<PASSWORD>`**:

```
postgresql://doadmin:<PASSWORD>@d2-vitals-db-do-user-36533485-0.m.db.ondigitalocean.com:25060/defaultdb?sslmode=require
```

Breakdown of each piece:

| Part | Value | What it is |
|---|---|---|
| Protocol | `postgresql://` | We're talking to a PostgreSQL DB |
| User | `doadmin` | Admin user — you'll have read access |
| Password | `<PASSWORD>` | What you got in Step 1 |
| Host | `d2-vitals-db-do-user-36533485-0.m.db.ondigitalocean.com` | DigitalOcean Managed Postgres |
| Port | `25060` | Custom port (not the default 5432) |
| Database | `defaultdb` | The DB name on that server |
| `?sslmode=require` | required | DigitalOcean rejects connections without TLS |

**Best practice — keep the password in an environment variable, not your code:**

```bash
# In your terminal, before running Python:
export DATABASE_URL="postgresql://doadmin:THE_REAL_PASSWORD@d2-vitals-db-do-user-36533485-0.m.db.ondigitalocean.com:25060/defaultdb?sslmode=require"
```

(On Windows PowerShell use `$env:DATABASE_URL = "..."`.)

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

You should see something like `rows in vitals_readings: 1304`. If you do,
your connection works.

If you don't, see [Troubleshooting](#troubleshooting) at the bottom.

---

## Step 5 — Understand the data

There's one table you care about: **`vitals_readings`**. One row per second per
device. Here's every column:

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
| `risk_score` | `REAL` | **Currently `null`** — D2 isn't computing this; if you want to fill it in your output that's fine, just send to D3 |
| `model_version` | `TEXT` | The version label of whatever scored the row |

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
| `psycopg2.OperationalError: SSL connection is required` | URL is missing the SSL flag | Add `?sslmode=require` at the end of your `DATABASE_URL` |
| `psycopg2.OperationalError: FATAL: password authentication failed` | Wrong password, or it was rotated | Ask the DB owner for the current password and re-export `DATABASE_URL` |
| `psycopg2.OperationalError: could not translate host name` | Typo in the host | Check the host string exactly: `d2-vitals-db-do-user-36533485-0.m.db.ondigitalocean.com` |
| `psycopg2.OperationalError: timeout expired` | Firewall / network issue | DigitalOcean has the DB open to all IPs. If you still time out, try a different network or ask the DB owner whether trusted-sources got restricted |
| `KeyError: 'DATABASE_URL'` | You forgot to `export DATABASE_URL=...` before running | Set the env var, then re-run |
| Query returns 0 rows | The `WHERE` filter is too tight, or D1's producer is paused | Try removing the `contact_ok` and time filters; if still 0, ask the DB owner if the worker is running |
| `ModuleNotFoundError: No module named 'psycopg2'` | Driver not installed | `pip install psycopg2-binary` |

---

## Quick reference

- **Connection URL template:** `postgresql://doadmin:<PASSWORD>@d2-vitals-db-do-user-36533485-0.m.db.ondigitalocean.com:25060/defaultdb?sslmode=require`
- **Table you read:** `vitals_readings`
- **Always filter junk with:** `WHERE contact_ok = true`
- **Don't write back to D2.** Send your output to D3 over HTTP.
