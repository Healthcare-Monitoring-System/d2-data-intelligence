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

import hashlib
import logging
import sys
from pathlib import Path
from typing import List

import psycopg2

from d2.config import get_settings, sync_database_url

log = logging.getLogger(__name__)


MIGRATIONS_TABLE = "schema_migrations"


def _ensure_migrations_table(cur) -> None:
    cur.execute(
        f"""
        CREATE TABLE IF NOT EXISTS {MIGRATIONS_TABLE} (
            id SERIAL PRIMARY KEY,
            filename TEXT NOT NULL UNIQUE,
            checksum TEXT NOT NULL,
            applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """
    )


def _applied_migrations(cur) -> List[str]:
    cur.execute(f"SELECT filename, checksum FROM {MIGRATIONS_TABLE} ORDER BY id")
    return {row[0]: row[1] for row in cur.fetchall()}


def _checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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
                # ensure migrations bookkeeping exists
                _ensure_migrations_table(cur)
                applied = _applied_migrations(cur)

                to_apply = []
                for path in sql_files:
                    name = path.name
                    content = path.read_text(encoding="utf-8")
                    chksum = _checksum(content)

                    if name in applied:
                        if applied[name] != chksum:
                            log.error("migration file %s was changed after being applied: aborting", name)
                            raise RuntimeError(f"migration changed after apply: {name}")
                        log.info("skipping already-applied %s", name)
                        continue

                    # safety: prevent destructive init from running against non-empty DB
                    if name == "0001_init.sql":
                        # if any migration rows exist then this is not a fresh DB
                        cur.execute(f"SELECT count(1) FROM {MIGRATIONS_TABLE}")
                        count = cur.fetchone()[0]
                        if count > 0:
                            log.error(
                                "refusing to apply %s on a DB with existing migrations; create an incremental migration instead",
                                name,
                            )
                            raise RuntimeError("cannot apply destructive 0001_init.sql on non-fresh DB")

                    to_apply.append((name, content, chksum))

                if not to_apply:
                    log.info("no new migrations to apply")
                    return 0

                for name, content, chksum in to_apply:
                    log.info("applying %s", name)
                    cur.execute(content)
                    cur.execute(
                        f"INSERT INTO {MIGRATIONS_TABLE} (filename, checksum) VALUES (%s, %s)",
                        (name, chksum),
                    )
                log.info("migrations applied: %d", len(to_apply))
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
