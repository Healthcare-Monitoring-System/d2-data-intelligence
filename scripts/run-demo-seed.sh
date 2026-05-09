#!/usr/bin/env bash
set -euo pipefail

DATABASE_URL="${DATABASE_URL:-}"
DEMO_SEED_SQL="${DEMO_SEED_SQL:-src/d2/db/seeds/demo/medipulse_admin_demo_seed.sql}"

if [[ -z "$DATABASE_URL" ]]; then
  echo "DATABASE_URL is required" >&2
  exit 1
fi

if [[ ! -f "$DEMO_SEED_SQL" ]]; then
  echo "Demo seed SQL not found: $DEMO_SEED_SQL" >&2
  exit 1
fi

if ! command -v psql >/dev/null 2>&1; then
  echo "psql is required to run the demo seed" >&2
  exit 1
fi

echo "Applying manual demo seed: $DEMO_SEED_SQL"
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f "$DEMO_SEED_SQL"
echo "Demo seed complete"
