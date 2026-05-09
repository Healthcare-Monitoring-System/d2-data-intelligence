# Database migrations

**Runner:** `python -m d2.db.migrations.run` for local/disposable D2 analytics migrations. It executes every `*.sql` file in this folder in **lexicographic order**.

## Ownership Boundary

The backend repository owns MediPulse core app schema migrations for shared production databases, including identity/domain tables such as `users`, `doctor`, `patients`, `devices`, `care_team`, `alerts`, `patient_device_assignments`, `audit_events`, and Keycloak sync fields like `users.keycloak_sub`.

D2 owns analytics/model/vitals-specific changes and local disposable development schemas. Do not add production migrations here that redefine, drop, or overwrite backend-owned core auth/domain tables. Coordinate shared DB changes in the backend repo first.

The D2 Kubernetes base does not run this migration folder automatically. Backend migrations run through the backend repo's `backend-migrate` Job and record shared schema history in `schema_migrations`. The D2 local runner records only its disposable/local history in `d2_schema_migrations`. Keep demo/test seeds out of Argo CD deploy paths.

This folder must not contain SQL that creates, drops, or alters backend-owned core tables (`users`, `doctor`, `patients`, `organizations`) for shared environments.

The old destructive standalone schema bootstrap was moved to `src/d2/db/dev-bootstrap/0001_dev_standalone_bootstrap.sql`. It is dev-only and must not be run against shared/prod-like databases.

**Demo seed**

- Idempotent admin/demo seed for frontend dashboard testing.
- Does not delete real rows and does not touch real Keycloak login users.
- Manual/on-demand only. Do not include this file in an automatic deployment pipeline.
- Path: `src/d2/db/seeds/demo/medipulse_admin_demo_seed.sql`
- Demo boundary:
  - organization: `MediPulse Demo Hospital`
  - emails: `@demo.medipulse.local`
  - devices: `DEMO-DEVICE-*`
- Demo users keep `keycloak_sub = NULL` unless you later create matching demo Keycloak accounts.

**Adding changes**

- Prefer a new file **`0002_*.sql`** for incremental changes once you need to preserve data.
- Coordinate with `BACKEND_DATABASE_CONTRACT.md` / D3 and with `src/d2/db/repository.py`.

Apply with **`DATABASE_URL`** set in repo-root **`.env`**.

Run the demo seed manually:

```bash
DATABASE_URL="postgresql://..." scripts/run-demo-seed.sh
```

Validation queries:

```sql
SELECT email, keycloak_sub, role
FROM users
WHERE email IN ('admin@test.com', 'doctor@test.com', 'patient@test.com')
ORDER BY email;

SELECT count(*) AS demo_users
FROM users
WHERE email LIKE '%@demo.medipulse.local';

SELECT count(*) AS demo_users_with_keycloak_sub
FROM users
WHERE email LIKE '%@demo.medipulse.local'
  AND keycloak_sub IS NOT NULL;

SELECT column_name
FROM information_schema.columns
WHERE table_name = 'users'
  AND column_name = 'keycloak_sub';
```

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

- The runner records applied files in the `d2_schema_migrations` table and refuses to reapply or silently change files that were already applied.
- If a migration file's contents change after being applied, the runner aborts and logs an error — update the team instead of editing history.

If you need help converting an existing local schema change into an incremental migration file, ask and I can generate a template SQL migration for you.
