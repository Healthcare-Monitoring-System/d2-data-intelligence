-- D2 full initial schema — single bootstrap script for Postgres / Supabase.
--
-- Domain: organizations, patients, doctors, devices, assignments, care team,
-- consents, clinician notes, audit trail, vitals, alerts (with optional patient link),
-- alert notification log, model_predictions, model_runs.
-- Auth (passwords / sessions) omitted — bind doctors via external_identity_sub when ready.
--
-- Field rules (D1 ingest):
--   * pulse = 0        -> no finger contact (stored as 0; contact_ok flips false)
--   * blood_oxygen = 0 -> no finger contact
--   * temperature ~33  -> probe off body / ambient reading
--   * accel/gyro       -> NOT persisted; covered by is_falling / is_moving

-- ---------------------------------------------------------------------------
-- organizations (hospital / clinic / unit)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS organizations (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    slug        TEXT UNIQUE,
    meta        JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_organizations_slug ON organizations (slug);

-- ---------------------------------------------------------------------------
-- patients
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS patients (
    id               BIGSERIAL PRIMARY KEY,
    organization_id  BIGINT REFERENCES organizations (id) ON DELETE SET NULL,
    full_name        TEXT,
    date_of_birth    DATE,
    gender           TEXT,
    notes            TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_patients_org ON patients (organization_id);
CREATE INDEX IF NOT EXISTS ix_patients_created_at ON patients (created_at DESC);

-- ---------------------------------------------------------------------------
-- doctors / clinical staff
-- external_identity_sub: OIDC subject / Supabase Auth user id — filled by auth team
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS doctors (
    id                    BIGSERIAL PRIMARY KEY,
    organization_id       BIGINT REFERENCES organizations (id) ON DELETE SET NULL,
    email                 TEXT UNIQUE,
    display_name          TEXT NOT NULL,
    role                  TEXT DEFAULT 'doctor',
    active                BOOLEAN NOT NULL DEFAULT TRUE,
    external_identity_sub TEXT UNIQUE,
    created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_doctors_org ON doctors (organization_id);
CREATE INDEX IF NOT EXISTS ix_doctors_active ON doctors (active) WHERE active = TRUE;
CREATE INDEX IF NOT EXISTS ix_doctors_external_sub ON doctors (external_identity_sub)
    WHERE external_identity_sub IS NOT NULL;

-- ---------------------------------------------------------------------------
-- devices — device_id strings must align with vitals_readings.device_id
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS devices (
    device_id        TEXT PRIMARY KEY,
    label            TEXT,
    hardware_model   TEXT,
    firmware_version TEXT,
    registered_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    meta             JSONB NOT NULL DEFAULT '{}'::JSONB,
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- patient <-> device over time (valid_to IS NULL = current assignment)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS patient_device_assignments (
    id              BIGSERIAL PRIMARY KEY,
    patient_id      BIGINT NOT NULL REFERENCES patients (id) ON DELETE CASCADE,
    device_id       TEXT NOT NULL REFERENCES devices (device_id) ON DELETE CASCADE,
    valid_from      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    valid_to        TIMESTAMPTZ,
    CONSTRAINT chk_assignment_window CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE INDEX IF NOT EXISTS ix_pda_patient_valid ON patient_device_assignments (
    patient_id, valid_from DESC
);
CREATE INDEX IF NOT EXISTS ix_pda_device_valid ON patient_device_assignments (
    device_id, valid_from DESC
);
CREATE INDEX IF NOT EXISTS ix_pda_current_device ON patient_device_assignments (device_id)
    WHERE valid_to IS NULL;

-- ---------------------------------------------------------------------------
-- doctor <-> patient access
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS care_team (
    id           BIGSERIAL PRIMARY KEY,
    doctor_id    BIGINT NOT NULL REFERENCES doctors (id) ON DELETE CASCADE,
    patient_id   BIGINT NOT NULL REFERENCES patients (id) ON DELETE CASCADE,
    relationship TEXT NOT NULL DEFAULT 'primary',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (doctor_id, patient_id)
);

CREATE INDEX IF NOT EXISTS ix_care_team_patient ON care_team (patient_id);
CREATE INDEX IF NOT EXISTS ix_care_team_doctor ON care_team (doctor_id);

-- ---------------------------------------------------------------------------
-- patient_consents — e.g. monitoring, data sharing (no legal text stored here)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS patient_consents (
    id            BIGSERIAL PRIMARY KEY,
    patient_id    BIGINT NOT NULL REFERENCES patients (id) ON DELETE CASCADE,
    consent_type  TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'active',
    recorded_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    revoked_at    TIMESTAMPTZ,
    details       JSONB NOT NULL DEFAULT '{}'::JSONB,
    CONSTRAINT chk_consent_revoked CHECK (revoked_at IS NULL OR revoked_at >= recorded_at)
);

CREATE INDEX IF NOT EXISTS ix_consents_patient_type ON patient_consents (
    patient_id, consent_type, recorded_at DESC
);

-- ---------------------------------------------------------------------------
-- clinician_notes — free-text chart notes (access enforced in app layer)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS clinician_notes (
    id           BIGSERIAL PRIMARY KEY,
    patient_id   BIGINT NOT NULL REFERENCES patients (id) ON DELETE CASCADE,
    doctor_id    BIGINT REFERENCES doctors (id) ON DELETE SET NULL,
    body         TEXT NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_clinician_notes_patient ON clinician_notes (patient_id, created_at DESC);

-- ---------------------------------------------------------------------------
-- audit_events — PHI access / notable actions (minimal; expand as needed)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_events (
    id              BIGSERIAL PRIMARY KEY,
    ts              TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actor_type      TEXT NOT NULL DEFAULT 'system',
    doctor_id       BIGINT REFERENCES doctors (id) ON DELETE SET NULL,
    patient_id      BIGINT REFERENCES patients (id) ON DELETE SET NULL,
    device_id       TEXT,
    action          TEXT NOT NULL,
    payload         JSONB NOT NULL DEFAULT '{}'::JSONB
);

CREATE INDEX IF NOT EXISTS ix_audit_ts ON audit_events (ts DESC);
CREATE INDEX IF NOT EXISTS ix_audit_patient_ts ON audit_events (patient_id, ts DESC)
    WHERE patient_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_audit_doctor_ts ON audit_events (doctor_id, ts DESC)
    WHERE doctor_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- vitals_readings — one row per D1 message after scoring
-- No FK vitals.device_id -> devices: ingest may precede device registration row.
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS vitals_readings (
    id              BIGSERIAL PRIMARY KEY,
    device_id       TEXT        NOT NULL,
    ts              TIMESTAMPTZ NOT NULL,
    patient_id      BIGINT REFERENCES patients (id) ON DELETE SET NULL,
    pulse           INTEGER,
    blood_oxygen    REAL,
    temperature     REAL,
    is_falling      BOOLEAN     NOT NULL DEFAULT FALSE,
    is_moving       BOOLEAN     NOT NULL DEFAULT FALSE,
    contact_ok      BOOLEAN     NOT NULL,
    hr_status       TEXT,
    spo2_status     TEXT,
    temp_status     TEXT,
    overall_status  TEXT,
    risk_score      REAL,
    model_version   TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_vitals_device_ts ON vitals_readings (device_id, ts DESC);
CREATE INDEX IF NOT EXISTS ix_vitals_status_ts ON vitals_readings (overall_status, ts DESC);

-- ---------------------------------------------------------------------------
-- alerts — Kafka mirror; optional patient_id for clinician views
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alerts (
    id              BIGSERIAL PRIMARY KEY,
    device_id       TEXT        NOT NULL,
    patient_id      BIGINT REFERENCES patients (id) ON DELETE SET NULL,
    ts              TIMESTAMPTZ NOT NULL,
    severity        TEXT        NOT NULL,
    reason          TEXT        NOT NULL,
    payload         JSONB       NOT NULL,
    acknowledged    BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_alerts_device_ts ON alerts (device_id, ts DESC);
CREATE INDEX IF NOT EXISTS ix_alerts_patient_ts ON alerts (patient_id, ts DESC)
    WHERE patient_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_alerts_unack ON alerts (acknowledged, ts DESC);

-- ---------------------------------------------------------------------------
-- alert_notifications — delivery attempts to D3 / email / push gateways
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS alert_notifications (
    id              BIGSERIAL PRIMARY KEY,
    alert_id        BIGINT NOT NULL REFERENCES alerts (id) ON DELETE CASCADE,
    channel         TEXT NOT NULL,
    recipient       TEXT,
    doctor_id       BIGINT REFERENCES doctors (id) ON DELETE SET NULL,
    status          TEXT NOT NULL DEFAULT 'pending',
    detail          TEXT,
    payload         JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sent_at         TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_alert_notif_alert ON alert_notifications (alert_id);
CREATE INDEX IF NOT EXISTS ix_alert_notif_status ON alert_notifications (status, created_at DESC);

-- ---------------------------------------------------------------------------
-- model_predictions — horizon e.g. 0 vs 30 minutes
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS model_predictions (
    id                            BIGSERIAL PRIMARY KEY,
    vitals_reading_id             BIGINT REFERENCES vitals_readings (id) ON DELETE SET NULL,
    device_id                     TEXT NOT NULL,
    ts                            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    model_name                    TEXT NOT NULL DEFAULT 'risk',
    model_version                 TEXT,
    prediction_horizon_minutes    INT NOT NULL DEFAULT 0,
    risk_score                    REAL,
    risk_level                    INTEGER,
    probabilities                 JSONB,
    extra                         JSONB NOT NULL DEFAULT '{}'::JSONB,
    created_at                    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_horizon_nonneg CHECK (prediction_horizon_minutes >= 0)
);

CREATE INDEX IF NOT EXISTS ix_model_pred_device_ts ON model_predictions (device_id, ts DESC);
CREATE INDEX IF NOT EXISTS ix_model_pred_reading ON model_predictions (vitals_reading_id)
    WHERE vitals_reading_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_model_pred_model_horizon ON model_predictions (
    model_name, prediction_horizon_minutes, ts DESC
);

-- ---------------------------------------------------------------------------
-- model_runs — training / batch lineage
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS model_runs (
    id              BIGSERIAL PRIMARY KEY,
    external_run_id TEXT UNIQUE,
    model_name      TEXT NOT NULL,
    model_version   TEXT,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at     TIMESTAMPTZ,
    metrics         JSONB,
    config          JSONB,
    dataset_ref     TEXT,
    notes           TEXT
);

CREATE INDEX IF NOT EXISTS ix_model_runs_started ON model_runs (started_at DESC);

-- ---------------------------------------------------------------------------
-- Upgrade path: databases created from an older revision of this script
-- ---------------------------------------------------------------------------
ALTER TABLE organizations ADD COLUMN IF NOT EXISTS meta JSONB NOT NULL DEFAULT '{}'::JSONB;

ALTER TABLE patients
    ADD COLUMN IF NOT EXISTS organization_id BIGINT REFERENCES organizations (id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS ix_patients_org ON patients (organization_id);

ALTER TABLE doctors
    ADD COLUMN IF NOT EXISTS organization_id BIGINT REFERENCES organizations (id) ON DELETE SET NULL;
ALTER TABLE doctors
    ADD COLUMN IF NOT EXISTS external_identity_sub TEXT UNIQUE;
CREATE INDEX IF NOT EXISTS ix_doctors_org ON doctors (organization_id);
CREATE INDEX IF NOT EXISTS ix_doctors_external_sub ON doctors (external_identity_sub)
    WHERE external_identity_sub IS NOT NULL;

ALTER TABLE vitals_readings
    ADD COLUMN IF NOT EXISTS patient_id BIGINT REFERENCES patients (id) ON DELETE SET NULL;

ALTER TABLE alerts
    ADD COLUMN IF NOT EXISTS patient_id BIGINT REFERENCES patients (id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS ix_vitals_patient_ts ON vitals_readings (patient_id, ts DESC)
    WHERE patient_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS ix_alerts_patient_ts ON alerts (patient_id, ts DESC)
    WHERE patient_id IS NOT NULL;
