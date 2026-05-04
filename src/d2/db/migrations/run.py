"""
Tiny SQL migration runner.

Runs every `*.sql` file in this directory in lexicographic order against the
configured `DATABASE_URL`. The current `0001_init.sql` is **destructive**
(drops then creates); safe to re-run only when that wipe is acceptable. Promote
to Alembic if you need incremental, non-wiping migrations.

Usage:
    python -m d2.db.migrations.run
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import psycopg2

from d2.config import get_settings, sync_database_url

log = logging.getLogger(__name__)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = get_settings()
    sync_url = sync_database_url(settings.database_url)
    log.info("connecting to %s", _redact(sync_url))

    here = Path(__file__).resolve().parent
    sql_files = sorted(here.glob("*.sql"))
    if not sql_files:
        log.warning("no .sql files found in %s", here)
        return 0

    sslmode = "require" if settings.pg_ssl_required else None
    conn = psycopg2.connect(sync_url, sslmode=sslmode) if sslmode else psycopg2.connect(sync_url)
    try:
        with conn:
            with conn.cursor() as cur:
                for path in sql_files:
                    log.info("applying %s", path.name)
                    cur.execute(path.read_text(encoding="utf-8"))
        log.info("migrations applied: %d", len(sql_files))
    finally:
        conn.close()
    return 0


def _redact(url: str) -> str:
    if "@" not in url:
        return url
    head, tail = url.split("@", 1)
    if "//" in head and ":" in head.split("//", 1)[1]:
        scheme, rest = head.split("//", 1)
        user = rest.split(":", 1)[0]
        return f"{scheme}//{user}:***@{tail}"
    return url


if __name__ == "__main__":
    sys.exit(main())
