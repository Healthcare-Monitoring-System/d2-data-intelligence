# Run & monitor the live worker — daily-use cheat sheet

This is the short companion to [`HOW_TO_RUN.md`](HOW_TO_RUN.md). Use it once everything
is already installed; it just covers the recurring tasks: **start the worker, check
that data is flowing, watch it live, stop cleanly**.

---

## Start the worker

Open a terminal in the **repo root** (the folder with `pyproject.toml`):

```bash
cd /path/to/medical_d2
set PYTHONPATH=src
python -m d2.streaming.worker
```

(PowerShell: `$env:PYTHONPATH = "src"` before `python -m d2.streaming.worker`.)

Wait ~10 seconds. You should see, in order:

```
INFO d2.streaming.kafka_io creating Kafka consumer ...
INFO kafka.coordinator Successfully joined group d2-scoring-workers
INFO kafka.consumer.fetcher Resetting offset for partition ... to offset NNNNN
INFO __main__ worker started; waiting for messages on pulse-data
```

After that the worker sits silently. Each message D1 produces becomes a new row in
`vitals_readings` (and possibly `alerts`).

> Run from the **repo root** when you can. **Settings load `.env` from the repo root**
> (see `src/d2/config.py`), not from the shell’s current directory — but keeping
> **`cd` to the repo root** avoids confusion with relative paths (e.g. Kafka certs).

---

## Stop the worker (preferred)

In the worker's terminal: **press `Ctrl+C`**.

It finishes the current message, flushes the producer, closes the consumer, and
exits. Takes <1 second. You'll see:

```
INFO __main__ received signal 2 — shutting down after current message
INFO __main__ flushing producer + closing consumer
```

That's a clean stop. The Kafka consumer group commits and is ready for next time.

### Other ways to stop (only if you can't get to the terminal)

| Situation | Command |
|---|---|
| Closed the terminal but the python.exe is still alive | `tasklist //FI "IMAGENAME eq python.exe"` then `taskkill //F //PID <pid>` |
| You want to kill all stray python processes | `taskkill //F //IM python.exe` (be careful — this kills *every* Python on your machine, including notebooks etc.) |

Avoid yanking the network or hard-killing the OS — the consumer group sits "live"
on the broker for ~15 seconds before timing out, which slows your next start.

---

## Is data being stored right now?

Three quick checks, in increasing depth.

### Check 1 — process is running

```bash
tasklist //FI "IMAGENAME eq python.exe"
```

If you see a `python.exe` row with reasonable memory usage (40-80 MB), the worker
is up. If the list is empty, it's not running — go back to the start section.

### Check 2 — row count is climbing

Run this twice, ~10 seconds apart, from **repo root** with **`PYTHONPATH=src`** (same as the worker):

```bash
python -c "
import asyncio
from sqlalchemy import text
from d2.db.connection import get_session_maker, dispose_engine
async def m():
    sm = get_session_maker()
    async with sm() as s:
        r = await s.execute(text('SELECT COUNT(*) FROM vitals_readings'))
        print('rows:', r.scalar())
    await dispose_engine()
asyncio.run(m())
"
```

If the second number is bigger, data is flowing. ~1 row per second is normal when
D1 is producing actively; less if D1 is idle.

### Check 3 — newest reading is recent

(Again **`PYTHONPATH=src`** from repo root.)

```bash
python -c "
import asyncio
from datetime import datetime, timezone
from sqlalchemy import text
from d2.db.connection import get_session_maker, dispose_engine
async def m():
    sm = get_session_maker()
    async with sm() as s:
        r = await s.execute(text('SELECT MAX(ts) FROM vitals_readings'))
        latest = r.scalar()
        if latest:
            age = (datetime.now(timezone.utc) - latest).total_seconds()
            print(f'newest_ts={latest}, age={age:.1f}s')
    await dispose_engine()
asyncio.run(m())
"
```

`age` of a few seconds → live. `age` of minutes → either D1 paused or the worker
stopped. Cross-check with Check 1.

---

## Watch the data live in DBeaver

Connect first using [`DBEAVER_SETUP.md`](DBEAVER_SETUP.md). Then:

### Quickest way to see the newest rows

1. Top menu: **SQL Editor → New SQL Editor** (or `Ctrl+Alt+Enter`).
2. Paste:
   ```sql
   SELECT id, device_id, ts, pulse, blood_oxygen, temperature,
          contact_ok, overall_status
   FROM vitals_readings
   ORDER BY ts DESC
   LIMIT 50;
   ```
3. Press **`Ctrl+Enter`** to run. Newest 50 rows appear, newest at the top.
4. Press `Ctrl+Enter` again at any time to re-run — every press shows whatever the
   worker just inserted.

### If you opened the table view directly (right-click → View Data)

- DBeaver only fetches **200 rows per page** by default. The bottom toolbar shows
  `200` in a box — increase to `10000` and click **Refresh** (`F5`) to see more.
- Click the **`ts`** column header twice to sort descending — newest at top.
- Click **Refresh** (`F5`) any time to re-fetch.

### What "all-zero / temp=33.x" rows mean

Per `D1_Outputs/Output_instructions.txt`:
- `pulse=0` and `blood_oxygen=0` → no finger on the sensor right now.
- `temperature ≈ 33-34` → probe is off-body, reading ambient.
- `contact_ok=false` is the easy filter for "device idle".

When D1 puts the sensor on someone's finger you'll see real values like
`pulse=78, blood_oxygen=96.04, temperature=36.6, contact_ok=true`.

---

## Common quick fixes

| Symptom | What to try |
|---|---|
| Worker logs `NoBrokersAvailable` and exits | Check `infra/certs/{ca.pem, service.cert, service.key}` exist. Try again — Aiven's SSL handshake on Windows is sometimes flaky on the first attempt. |
| Worker connects but no rows are landing | D1's producer is paused. Check Aiven console (or ask D1). Worker will pick up automatically when D1 resumes. |
| `Event loop is closed` errors mid-run | `pip install greenlet` (already in `requirements.txt` — re-run `pip install -r requirements.txt`). |
| DB shows old data only | DBeaver caches the page — click **Refresh** / `F5`, or re-run your `SELECT`. |
| `/ready` returns 503 | **`DATABASE_URL`** wrong, TLS off, DNS (try **Supabase pooler**), or password with unescaped **`@`** in the URI. Fix **repo-root** `.env` and restart the API. |

---

## Cheat-sheet (one-liners)

```bash
# start worker — repo root, PYTHONPATH=src (needed for package imports)
cd /path/to/medical_d2
# Windows cmd:  set PYTHONPATH=src
# Bash/macOS:   export PYTHONPATH=src
python -m d2.streaming.worker

# stop worker  → Ctrl+C in its terminal

# row count right now
python -c "import asyncio; from sqlalchemy import text; from d2.db.connection import get_session_maker, dispose_engine; \
async def m():\
 sm=get_session_maker();\
 async with sm() as s: r=await s.execute(text('SELECT COUNT(*) FROM vitals_readings')); print(r.scalar())\
 await dispose_engine();\
asyncio.run(m())"

# newest reading right now (use the script in Check 3 above — multiline is cleaner)

# kill any stray python.exe (Windows)
tasklist //FI "IMAGENAME eq python.exe"
taskkill //F //PID <pid>
```
