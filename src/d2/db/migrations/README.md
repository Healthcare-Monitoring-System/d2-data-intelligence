# Database migrations

**What to do here**

- Add versioned migration files (Alembic, Flyway, or plain SQL with numeric prefixes).
- The initial schema (`0001_init.sql`) defines patients/devices/doctors, vitals ingestion,
  alerts, prediction storage, and model run lineage — see comments in that file.
  - Raw vital rows → `vitals_readings`; optional linkage via `patient_id`
  - Model outputs → `model_predictions` (+ `risk_score` on vitals_row)
- **Never** edit applied migrations in place — add a new migration to change schema.

Coordinate table/column names with `docs/INTEGRATION_D3.md` and D3’s expected REST responses.
