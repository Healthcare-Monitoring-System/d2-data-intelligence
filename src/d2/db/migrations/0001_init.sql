-- D2 initial schema. Two tables: vitals_readings (one row per D1 message after scoring),
-- alerts (subset of critical/warning rows; mirrored to the `alerts` Kafka topic).
--
-- Field rules (from Kafka stream and database/D1_Outputs/Output_instructions.txt):
--   * pulse = 0       -> no finger contact (stored as 0; contact_ok flips false)
--   * blood_oxygen = 0-> no finger contact
--   * temperature ~33 -> probe off body / ambient reading
--   * accel/gyro      -> NOT persisted; covered by is_falling / is_moving

CREATE TABLE IF NOT EXISTS vitals_readings (
    id              BIGSERIAL PRIMARY KEY,
    device_id       TEXT        NOT NULL,
    ts              TIMESTAMPTZ NOT NULL,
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

CREATE TABLE IF NOT EXISTS alerts (
    id              BIGSERIAL PRIMARY KEY,
    device_id       TEXT        NOT NULL,
    ts              TIMESTAMPTZ NOT NULL,
    severity        TEXT        NOT NULL,
    reason          TEXT        NOT NULL,
    payload         JSONB       NOT NULL,
    acknowledged    BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_alerts_device_ts ON alerts (device_id, ts DESC);
CREATE INDEX IF NOT EXISTS ix_alerts_unack ON alerts (acknowledged, ts DESC);
