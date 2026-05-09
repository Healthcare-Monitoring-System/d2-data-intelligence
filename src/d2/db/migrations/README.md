# Database migrations

**Runner:** `python -m d2.db.migrations.run` (or Docker **`migrate`** service). It executes every `*.sql` file in this folder in **lexicographic order**.

**`0001_init.sql` (current)**

- **Destructive on every run:** drops the D2 tables and enum types it owns (plus legacy names like `vitals_readings`, `doctors`, `alert_notifications`) and recreates the greenfield schema. **All data in those objects is removed** each time migrate runs.
- Use for **local Docker** / disposable dev DBs. **Do not** point this at production with live data unless you intend a full reset.

**`0002_medipulse_admin_demo_seed.sql`**

- Idempotent admin/demo seed for frontend dashboard testing.
- Does not delete real rows and does not touch real Keycloak login users.
- Demo boundary:
  - organization: `MediPulse Demo Hospital`
  - emails: `@demo.medipulse.local`
  - devices: `DEMO-DEVICE-*`
- Demo users keep `keycloak_sub = NULL` unless you later create matching demo Keycloak accounts.

**Adding changes**

- Prefer a new file **`0002_*.sql`** for incremental changes once you need to preserve data.
- Coordinate with `BACKEND_DATABASE_CONTRACT.md` / D3 and with `src/d2/db/repository.py`.

Apply with **`DATABASE_URL`** set in repo-root **`.env`**.

Developer workflow — avoiding migration conflicts
-----------------------------------------------

1. Make schema changes as SQL files in this folder. Use lexicographic prefixes, for example:

	 - `0002_add_contact_number.sql`
	 - `0003_backfill_patient_id.sql`

2. Keep migration files small and reversible when possible. Do not edit an already-applied file.

3. Commit the SQL file and push. After pulling a colleague's changes, always run the migration runner locally to bring your DB up-to-date.

Automating post-merge checks (recommended)
-----------------------------------------

Add a local `git` post-merge hook that checks for new migrations and runs them automatically. Example hook (place at `.git/hooks/post-merge` and mark executable):

```sh
#!/usr/bin/env bash
# post-merge: run new DB migrations if DATABASE_URL is set
set -e

REPO_ROOT=$(git rev-parse --show-toplevel || echo "$(pwd)")
MIGRATIONS_DIR="$REPO_ROOT/src/d2/db/migrations"

if [ -z "$DATABASE_URL" ]; then
	echo "[migrations] DATABASE_URL not set — skipping post-merge migration run"
	exit 0
fi

echo "[migrations] Running post-merge migrations"
PYTHONPATH="$REPO_ROOT/src" python -m d2.db.migrations.run || {
	echo "[migrations] Migration runner failed — please inspect and run manually"
	exit 1
}

echo "[migrations] Done"

```

Rules enforced by the runner
----------------------------

- The runner now records applied files in the `schema_migrations` table and refuses to reapply or silently change files that were already applied.
- If `0001_init.sql` is present and migrations already exist in the DB, the runner will refuse to run it to avoid destructive resets.
- If a migration file's contents change after being applied, the runner aborts and logs an error — update the team instead of editing history.

If you need help converting an existing local schema change into an incremental migration file, ask and I can generate a template SQL migration for you.
