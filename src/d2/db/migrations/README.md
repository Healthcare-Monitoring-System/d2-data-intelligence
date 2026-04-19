# Database migrations

**What to do here**

- Add versioned migration files (Alembic, Flyway, or plain SQL with numeric prefixes).
- The initial schema should support:
  - Raw vital events (ingestion audit)
  - Computed scores / risk levels (with `model_version`, timestamps)
  - Optional: outbox table for reliable downstream notification
- **Never** edit applied migrations in place — add a new migration to change schema.

Coordinate table/column names with `docs/INTEGRATION_D3.md` and D3’s expected REST responses.
