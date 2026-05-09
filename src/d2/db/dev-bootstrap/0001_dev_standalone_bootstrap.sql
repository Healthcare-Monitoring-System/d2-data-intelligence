-- =============================================================================
-- DEV-ONLY STANDALONE BOOTSTRAP.
--
-- Do not run this against a shared, staging, or production-like MediPulse DB.
-- The backend repo owns core identity/domain tables. This file exists only for
-- disposable local D2 development when no backend schema is available.
--
-- Greenfield schema — PostgreSQL 14+ (TIMESTAMPTZ, IDENTITY).
-- Postgres only (no vitals_readings — time series live in InfluxDB).
--
-- DESTRUCTIVE: each run drops the tables/types listed below (plus legacy D2
-- names) and recreates them. All data in those objects is lost. Intended for
-- local Docker / empty dev databases — not for production with live data.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- Tear down — children first (FK-safe), then enum types
-- ---------------------------------------------------------------------------
DROP TABLE IF EXISTS alert_notifications CASCADE;
DROP TABLE IF EXISTS assign_req CASCADE;
DROP TABLE IF EXISTS audit_events CASCADE;
DROP TABLE IF EXISTS clinician_notes CASCADE;
DROP TABLE IF EXISTS model_predictions CASCADE;
DROP TABLE IF EXISTS model_runs CASCADE;
DROP TABLE IF EXISTS alerts CASCADE;
DROP TABLE IF EXISTS care_team CASCADE;
DROP TABLE IF EXISTS patient_device_assignments CASCADE;
DROP TABLE IF EXISTS patient_consents CASCADE;
DROP TABLE IF EXISTS vitals_readings CASCADE;
DROP TABLE IF EXISTS doctor CASCADE;
DROP TABLE IF EXISTS doctors CASCADE;
DROP TABLE IF EXISTS patients CASCADE;
DROP TABLE IF EXISTS users CASCADE;
DROP TABLE IF EXISTS devices CASCADE;
DROP TABLE IF EXISTS organizations CASCADE;
DROP TABLE IF EXISTS critical_thresholds CASCADE;

DROP TYPE IF EXISTS assign_request_status CASCADE;
DROP TYPE IF EXISTS audit_action_category CASCADE;
DROP TYPE IF EXISTS care_relationship CASCADE;
DROP TYPE IF EXISTS connection_status_enum CASCADE;
DROP TYPE IF EXISTS device_type_enum CASCADE;
DROP TYPE IF EXISTS gender_enum CASCADE;
DROP TYPE IF EXISTS vital_status CASCADE;
DROP TYPE IF EXISTS user_role CASCADE;

-- ---------------------------------------------------------------------------
-- ENUM types
-- ---------------------------------------------------------------------------
CREATE TYPE user_role AS ENUM ('doctor', 'patient', 'admin', 'h_admin');

CREATE TYPE vital_status AS ENUM ('normal', 'warning', 'critical');

CREATE TYPE care_relationship AS ENUM ('primary', 'consulting', 'covering');

CREATE TYPE device_type_enum AS ENUM ('multi_sensor', 'other');

CREATE TYPE connection_status_enum AS ENUM ('connected', 'disconnected');

CREATE TYPE gender_enum AS ENUM ('male', 'female');

CREATE TYPE assign_request_status AS ENUM ('pending', 'approved', 'rejected');

CREATE TYPE audit_action_category AS ENUM (
    'login',
    'logout',
    'read_phi',
    'write_phi',
    'config_change',
    'alert_ack',
    'other'
);

-- ---------------------------------------------------------------------------
-- organizations
-- ---------------------------------------------------------------------------
CREATE TABLE organizations (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    address     TEXT,
    phone       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- users (login / profile)
-- ---------------------------------------------------------------------------
CREATE TABLE users (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email            TEXT NOT NULL UNIQUE,
    keycloak_sub     TEXT UNIQUE,
    first_name       TEXT NOT NULL,
    last_name        TEXT NOT NULL,
    role             user_role NOT NULL,
    avatar_url       TEXT,
    organization_id  BIGINT REFERENCES organizations (id) ON DELETE SET NULL,
    birth_day        DATE,
    contact_no       TEXT,
    gender             gender_enum,
    is_online          BOOLEAN NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_users_org ON users (organization_id);
CREATE INDEX ix_users_role ON users (role);

-- ---------------------------------------------------------------------------
-- critical_thresholds
-- ---------------------------------------------------------------------------
CREATE TABLE critical_thresholds (
    Id           BIGSERIAL PRIMARY KEY,
    vital        TEXT NOT NULL,
    min          REAL,
    max          REAL
);

-- ---------------------------------------------------------------------------
-- doctor — clinical profile row
-- ---------------------------------------------------------------------------
CREATE TABLE doctor (
    doctor_id        BIGSERIAL PRIMARY KEY,
    organization_id  BIGINT REFERENCES organizations (id) ON DELETE SET NULL,
    user_id          BIGINT NOT NULL UNIQUE REFERENCES users (id) ON DELETE CASCADE
);

CREATE INDEX ix_doctor_org ON doctor (organization_id);

-- ---------------------------------------------------------------------------
-- patients
-- ---------------------------------------------------------------------------
CREATE TABLE patients (
    id               BIGSERIAL PRIMARY KEY,
    organization_id  BIGINT REFERENCES organizations (id) ON DELETE SET NULL,
    user_id          BIGINT UNIQUE REFERENCES users (id) ON DELETE SET NULL,
    admitted_at      TIMESTAMPTZ,
    discharged_at    TIMESTAMPTZ,
    risk_score       REAL,
    overall_status   vital_status,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_patients_admit_discharge CHECK (
        discharged_at IS NULL
        OR admitted_at IS NULL
        OR discharged_at >= admitted_at
    )
);

CREATE INDEX ix_patients_org ON patients (organization_id);
CREATE INDEX ix_patients_user ON patients (user_id) WHERE user_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- devices — TEXT device_id matches Kafka / gateways (Influx tags)
-- ---------------------------------------------------------------------------
CREATE TABLE devices (
    device_id         TEXT PRIMARY KEY,
    label             TEXT,
    hardware_model    TEXT,
    firmware_version  TEXT,
    registered_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    meta              JSONB NOT NULL DEFAULT '{}'::jsonb,
    battery_level     SMALLINT CHECK (battery_level IS NULL OR (battery_level >= 0 AND battery_level <= 100)),
    device_type       device_type_enum NOT NULL DEFAULT 'multi_sensor',
    connection_status connection_status_enum NOT NULL DEFAULT 'disconnected'
);

-- ---------------------------------------------------------------------------
-- patient_device_assignments
-- ---------------------------------------------------------------------------
CREATE TABLE patient_device_assignments (
    id          BIGSERIAL PRIMARY KEY,
    patient_id  BIGINT NOT NULL REFERENCES patients (id) ON DELETE CASCADE,
    device_id   TEXT NOT NULL REFERENCES devices (device_id) ON DELETE CASCADE,
    valid_from  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    valid_to    TIMESTAMPTZ,
    CONSTRAINT chk_pda_window CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE INDEX ix_pda_patient ON patient_device_assignments (patient_id, valid_from DESC);
CREATE INDEX ix_pda_device ON patient_device_assignments (device_id, valid_from DESC);

-- ---------------------------------------------------------------------------
-- care_team
-- ---------------------------------------------------------------------------
CREATE TABLE care_team (
    id             BIGSERIAL PRIMARY KEY,
    patient_id     BIGINT NOT NULL REFERENCES patients (id) ON DELETE CASCADE,
    doctor_id      BIGINT NOT NULL REFERENCES doctor (doctor_id) ON DELETE CASCADE,
    relationship   care_relationship NOT NULL DEFAULT 'primary',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (doctor_id, patient_id)
);

CREATE INDEX ix_care_team_patient ON care_team (patient_id);
CREATE INDEX ix_care_team_doctor ON care_team (doctor_id);

-- ---------------------------------------------------------------------------
-- alerts — snapshot at alert time (no vitals_readings in Postgres)
-- ---------------------------------------------------------------------------
CREATE TABLE alerts (
    id              BIGSERIAL PRIMARY KEY,
    device_id       TEXT NOT NULL REFERENCES devices (device_id) ON DELETE CASCADE,
    patient_id      BIGINT REFERENCES patients (id) ON DELETE SET NULL,
    ts              TIMESTAMPTZ NOT NULL,
    pulse           INTEGER,
    blood_oxygen    REAL,
    temperature     REAL,
    is_falling      BOOLEAN NOT NULL DEFAULT FALSE,
    is_moving       BOOLEAN NOT NULL DEFAULT FALSE,
    hr_status       vital_status,
    spo2_status     vital_status,
    temp_status     vital_status,
    reason          TEXT NOT NULL,
    acknowledged    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_alerts_device_ts ON alerts (device_id, ts DESC);
CREATE INDEX ix_alerts_patient_ts ON alerts (patient_id, ts DESC) WHERE patient_id IS NOT NULL;
CREATE INDEX ix_alerts_unack ON alerts (acknowledged, ts DESC);

-- ---------------------------------------------------------------------------
-- model_predictions — no vitals_reading_id; optional Influx correlation
-- ---------------------------------------------------------------------------
CREATE TABLE model_predictions (
    id                            BIGSERIAL PRIMARY KEY,
    device_id                     TEXT NOT NULL,
    ts                            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    model_name                    TEXT NOT NULL DEFAULT 'risk',
    model_version                 TEXT,
    prediction_horizon_minutes    INTEGER NOT NULL DEFAULT 0,
    risk_score                    REAL,
    risk_level                    INTEGER,
    probabilities                 JSONB,
    extra                         JSONB NOT NULL DEFAULT '{}'::jsonb,
    influx_point_ref              TEXT,
    created_at                    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_model_pred_horizon CHECK (prediction_horizon_minutes >= 0)
);

CREATE INDEX ix_model_pred_device_ts ON model_predictions (device_id, ts DESC);

-- ---------------------------------------------------------------------------
-- model_runs
-- ---------------------------------------------------------------------------
CREATE TABLE model_runs (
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

-- ---------------------------------------------------------------------------
-- clinician_notes
-- ---------------------------------------------------------------------------
CREATE TABLE clinician_notes (
    id          BIGSERIAL PRIMARY KEY,
    patient_id  BIGINT NOT NULL REFERENCES patients (id) ON DELETE CASCADE,
    doctor_id   BIGINT REFERENCES doctor (doctor_id) ON DELETE SET NULL,
    note        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_clinician_notes_patient ON clinician_notes (patient_id, created_at DESC);

-- ---------------------------------------------------------------------------
-- audit_events
-- ---------------------------------------------------------------------------
CREATE TABLE audit_events (
    id             BIGSERIAL PRIMARY KEY,
    ts             TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    user_id        BIGINT REFERENCES users (id) ON DELETE SET NULL,
    action         audit_action_category NOT NULL DEFAULT 'other',
    action_detail  TEXT NOT NULL DEFAULT '',
    actor_role     user_role,
    payload        JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX ix_audit_ts ON audit_events (ts DESC);
CREATE INDEX ix_audit_user_ts ON audit_events (user_id, ts DESC) WHERE user_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- assign_req
-- ---------------------------------------------------------------------------
CREATE TABLE assign_req (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    org_id      BIGINT NOT NULL REFERENCES organizations (id) ON DELETE CASCADE,
    notes       TEXT,
    role        user_role NOT NULL,
    status      assign_request_status NOT NULL DEFAULT 'pending',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    decided_at  TIMESTAMPTZ
);

CREATE INDEX ix_assign_req_org_status ON assign_req (org_id, status, created_at DESC);
