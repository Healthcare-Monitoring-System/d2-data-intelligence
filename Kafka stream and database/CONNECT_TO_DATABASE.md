# Connect to D2's database — guide for the model-training member

You're the team member training/running the ML model. Your job is to **read raw vital
readings out of D2's Postgres database, score them with your model, then send the
scored results to D3** (the frontend team).

This guide shows you the simplest way to do that. You can use either the **REST API**
(easiest, no DB driver needed) or **direct SQL** (faster for big batches).

---

## 1. Two ways to read data

### Option A — REST API (recommended for first version)

You don't need the DB password or any SQL. Just hit HTTP endpoints. The person
running the API will give you a base URL like `http://localhost:8000` (or an ngrok URL
if they're hosting it on their laptop).

The endpoints you'll use:

| Endpoint | What it returns |
|---|---|
| `GET /v1/devices` | All known device IDs and how recently each one has been seen |
| `GET /v1/devices/{device_id}/latest` | The single most recent reading for a device |
| `GET /v1/devices/{device_id}/history?minutes=60&limit=1000` | Newest-first list of readings inside a time window |

Try one in a browser:
```
http://localhost:8000/v1/devices
```

You'll get JSON like:
```json
[
  {"device_id": "device_1", "last_seen": "2026-04-28T12:06:13Z", "reading_count": 30}
]
```

### Option B — direct SQL (faster for batch jobs)

Use this if you want to grab thousands of rows at once. You'll need the DB password
(ask the person who set up the DigitalOcean Postgres).

Connection details:
```
host:     d2-vitals-db-do-user-36533485-0.m.db.ondigitalocean.com
port:     25060
database: defaultdb
user:     doadmin
password: <ask the DB owner>
sslmode:  require
```

---

## 2. Minimal Python example — REST path

```python
# pip install requests
import requests

BASE_URL = "http://localhost:8000"   # ask the API owner for the real URL

# 1. Find devices
devices = requests.get(f"{BASE_URL}/v1/devices").json()
print("devices:", devices)

# 2. Pull the last hour of readings for the first device
device_id = devices[0]["device_id"]
history = requests.get(
    f"{BASE_URL}/v1/devices/{device_id}/history",
    params={"minutes": 60, "limit": 1000},
).json()

print(f"got {history['count']} readings for {device_id}")
# history["items"] is a list of reading dicts
for row in history["items"][:3]:
    print(row)
```

A reading dict looks like:
```json
{
  "device_id": "device_1",
  "ts": "2026-04-28T12:06:13.431786Z",
  "pulse": 78,                  // bpm; 0 = no finger contact
  "blood_oxygen": 96.04,        // %; 0 = no finger contact
  "temperature": 36.6,          // °C; ~33-34 = probe off body
  "is_falling": false,
  "is_moving": true,
  "contact_ok": true,           // pulse>0 AND blood_oxygen>0
  "hr_status":   "normal",      // normal | warning | critical | null
  "spo2_status": "normal",
  "temp_status": "normal",
  "overall_status": "normal",
  "risk_score": null,           // <-- this is what you'll fill in
  "model_version": "0.1.0"
}
```

---

## 3. Minimal Python example — direct SQL path

```python
# pip install sqlalchemy asyncpg psycopg2-binary
from sqlalchemy import create_engine, text

DATABASE_URL = (
    "postgresql://doadmin:<password>@"
    "d2-vitals-db-do-user-36533485-0.m.db.ondigitalocean.com:25060/"
    "defaultdb?sslmode=require"
)

engine = create_engine(DATABASE_URL)

with engine.connect() as conn:
    rows = conn.execute(text("""
        SELECT device_id, ts, pulse, blood_oxygen, temperature,
               is_falling, is_moving, contact_ok
        FROM vitals_readings
        WHERE ts >= NOW() - INTERVAL '1 hour'
        ORDER BY ts DESC
        LIMIT 1000
    """)).mappings().all()

print(f"loaded {len(rows)} rows")
for row in rows[:3]:
    print(dict(row))
```

---

## 4. Important data rules

These come from D1's `Output_instructions.txt`. Your model needs to handle them:

| Rule | What to do |
|---|---|
| `pulse = 0` or `blood_oxygen = 0` → no finger on sensor | Skip these rows, or treat as "device idle". The DB has `contact_ok = false` for these — easiest to filter `WHERE contact_ok = true`. |
| `temperature ≈ 33.88` → probe off body | The `temp_status` will already be `critical` for these. Decide whether to feed them to your model or skip. |
| Readings come in at roughly **1 per second per device**. | Your model probably wants windows (e.g. last 60 seconds), not single rows. Use the `history?minutes=N` endpoint or a time-windowed SQL query. |

---

## 5. Sending your model's output to D3

Once you've scored a reading, **post the result directly to D3's API** (the frontend
team's endpoint — ask them for the URL). Don't write back into D2's database.

A minimal example:
```python
import requests

D3_BASE_URL = "https://<d3's url>"   # ask the frontend team

scored = {
    "device_id": "device_1",
    "ts": "2026-04-28T12:06:13Z",
    "risk_score": 0.34,
    "model_version": "v1.0",
    "anomaly": False,
}
requests.post(f"{D3_BASE_URL}/api/scored-vitals", json=scored)
```

D3 will tell you the exact endpoint path, request shape, and any auth they need.

---

## 6. Troubleshooting

| Problem | Fix |
|---|---|
| `requests.exceptions.ConnectionError` on the API | API isn't running. Ask the API owner to start `python -m uvicorn d2.api.app:app --port 8000`. |
| `404 no readings for device 'device_X'` | That device hasn't produced any readings yet. Check `GET /v1/devices` first. |
| Empty `history` response | The time window may be too short. Try `?minutes=1440` (24h). Latest data may be older than 1h if D1's stream is paused. |
| `psycopg2.OperationalError: SSL connection is required` | You forgot `?sslmode=require` in the URL. |
| `password authentication failed` | The DB owner rotated the password. Ask them for the new one. |

---

## 7. Quick reference

- **API base URL**: `http://localhost:8000` (or whatever the API owner gives you)
- **Live Swagger UI**: `http://localhost:8000/docs` — click any endpoint and "Try it out"
- **Database direct**: `d2-vitals-db-do-user-36533485-0.m.db.ondigitalocean.com:25060/defaultdb` (user `doadmin`, sslmode `require`)
- **Tables**: `vitals_readings` (one row per second per device), `alerts` (subset that tripped a threshold)
