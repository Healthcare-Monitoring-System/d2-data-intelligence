-- Auth subjects observed from OIDC callbacks.
-- Keeps a minimal durable link of identity-sub values seen by this service.

CREATE TABLE IF NOT EXISTS auth_subjects (
    id            BIGSERIAL PRIMARY KEY,
    sub           TEXT NOT NULL UNIQUE,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_auth_subjects_last_seen_at ON auth_subjects (last_seen_at DESC);


-- Link auth_subjects to patients and doctors based on role.
-- Each auth subject can be associated with either a patient or doctor record (or neither initially).

ALTER TABLE patients
    ADD COLUMN IF NOT EXISTS auth_subject_id BIGINT REFERENCES auth_subjects (id) ON DELETE SET NULL UNIQUE;

ALTER TABLE doctors
    ADD COLUMN IF NOT EXISTS auth_subject_id BIGINT REFERENCES auth_subjects (id) ON DELETE SET NULL UNIQUE;

CREATE INDEX IF NOT EXISTS ix_patients_auth_subject ON patients (auth_subject_id)
    WHERE auth_subject_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_doctors_auth_subject ON doctors (auth_subject_id)
    WHERE auth_subject_id IS NOT NULL;
