# Database migrations

**Runner:** `python -m d2.db.migrations.run` (or Docker **`migrate`** service). It executes every `*.sql` file in this folder in **lexicographic order**.

**`0001_init.sql` (current)**

- **Destructive on every run:** drops the D2 tables and enum types it owns (plus legacy names like `vitals_readings`, `doctors`, `alert_notifications`) and recreates the greenfield schema. **All data in those objects is removed** each time migrate runs.
- Use for **local Docker** / disposable dev DBs. **Do not** point this at production with live data unless you intend a full reset.

**Adding changes**

- Prefer a new file **`0002_*.sql`** for incremental changes once you need to preserve data.
- Coordinate with `BACKEND_DATABASE_CONTRACT.md` / D3 and with `src/d2/db/repository.py`.

Apply with **`DATABASE_URL`** set in repo-root **`.env`**.
