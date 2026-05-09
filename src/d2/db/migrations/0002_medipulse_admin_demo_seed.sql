-- =============================================================================
-- MediPulse admin demo seed only.
--
-- Idempotent: rerunning this script updates deterministic demo records without
-- duplicating them.
--
-- Safety boundary: this script does not delete real Keycloak-synced users and
-- never touches real login users such as admin@test.com, doctor@test.com, or
-- patient@test.com. Demo users use @demo.medipulse.local and demo devices use
-- the DEMO-DEVICE- prefix. Demo users intentionally keep keycloak_sub = NULL
-- unless real demo Keycloak accounts are created later.
-- =============================================================================

BEGIN;

-- Schema compatibility for databases created before the backend Keycloak sync
-- migration restored identity cache columns.
ALTER TABLE users ADD COLUMN IF NOT EXISTS email text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS keycloak_sub text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name text;
ALTER TABLE users ADD COLUMN IF NOT EXISTS last_name text;

UPDATE users
SET email = 'local-user-' || id::text || '@placeholder.invalid'
WHERE email IS NULL OR btrim(email) = '';

UPDATE users
SET first_name = 'Unknown'
WHERE first_name IS NULL OR btrim(first_name) = '';

UPDATE users
SET last_name = 'User'
WHERE last_name IS NULL OR btrim(last_name) = '';

ALTER TABLE users ALTER COLUMN email SET NOT NULL;
ALTER TABLE users ALTER COLUMN first_name SET NOT NULL;
ALTER TABLE users ALTER COLUMN last_name SET NOT NULL;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'users'::regclass AND conname = 'users_email_key'
  ) THEN
    ALTER TABLE users ADD CONSTRAINT users_email_key UNIQUE (email);
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conrelid = 'users'::regclass AND conname = 'users_keycloak_sub_key'
  ) THEN
    ALTER TABLE users ADD CONSTRAINT users_keycloak_sub_key UNIQUE (keycloak_sub);
  END IF;
END $$;

-- Deterministic conflict targets for idempotent demo upserts.
CREATE UNIQUE INDEX IF NOT EXISTS ux_demo_seed_organizations_name
  ON organizations (name);

CREATE UNIQUE INDEX IF NOT EXISTS ux_demo_seed_pda_patient_device
  ON patient_device_assignments (patient_id, device_id);

CREATE UNIQUE INDEX IF NOT EXISTS ux_demo_seed_notes_patient_doctor_note
  ON clinician_notes (patient_id, doctor_id, note);

CREATE UNIQUE INDEX IF NOT EXISTS ux_demo_seed_assign_req_user_org_notes
  ON assign_req (user_id, org_id, notes);

CREATE UNIQUE INDEX IF NOT EXISTS ux_demo_seed_audit_user_action_detail
  ON audit_events (user_id, action, action_detail);

CREATE UNIQUE INDEX IF NOT EXISTS ux_demo_seed_alert_identity
  ON alerts (device_id, patient_id, ts, reason);

CREATE UNIQUE INDEX IF NOT EXISTS ux_demo_seed_model_pred_identity
  ON model_predictions (device_id, ts, model_name, model_version);

WITH demo_org AS (
  INSERT INTO organizations (name, address, phone)
  VALUES ('MediPulse Demo Hospital', '100 Demo Ward Ave', '+1-555-0100')
  ON CONFLICT (name) DO UPDATE
  SET address = EXCLUDED.address,
      phone = EXCLUDED.phone
  RETURNING id
),
demo_users AS (
  INSERT INTO users (email, keycloak_sub, first_name, last_name, role, organization_id, birth_day, contact_no, gender, is_online)
  SELECT email,
         NULL::text AS keycloak_sub,
         first_name,
         last_name,
         role::user_role,
         (SELECT id FROM demo_org),
         birth_day,
         contact_no,
         gender::gender_enum,
         is_online
  FROM (
    SELECT 'admin.demo@demo.medipulse.local', 'Demo', 'Admin', 'admin', NULL::date, '+1-555-1000', NULL::text, true
    UNION ALL
    SELECT 'doctor' || lpad(gs::text, 2, '0') || '@demo.medipulse.local', 'Demo', 'Doctor ' || gs::text, 'doctor', (date '1980-01-01' + (gs * 180))::date, '+1-555-11' || lpad(gs::text, 2, '0'), CASE WHEN gs % 2 = 0 THEN 'female' ELSE 'male' END, gs <= 3
    FROM generate_series(1, 10) AS gs
    UNION ALL
    SELECT 'patient' || lpad(gs::text, 2, '0') || '@demo.medipulse.local', 'Demo', 'Patient ' || gs::text, 'patient', (date '1990-01-01' + (gs * 120))::date, '+1-555-22' || lpad(gs::text, 2, '0'), CASE WHEN gs % 2 = 0 THEN 'female' ELSE 'male' END, gs <= 4
    FROM generate_series(1, 10) AS gs
  ) AS seed(email, first_name, last_name, role, birth_day, contact_no, gender, is_online)
  ON CONFLICT (email) DO UPDATE
  SET keycloak_sub = NULL,
      first_name = EXCLUDED.first_name,
      last_name = EXCLUDED.last_name,
      role = EXCLUDED.role,
      organization_id = EXCLUDED.organization_id,
      birth_day = EXCLUDED.birth_day,
      contact_no = EXCLUDED.contact_no,
      gender = EXCLUDED.gender,
      is_online = EXCLUDED.is_online,
      updated_at = NOW()
  RETURNING id, email, role, organization_id
),
demo_doctors AS (
  INSERT INTO doctor (user_id, organization_id)
  SELECT id, organization_id
  FROM demo_users
  WHERE role = 'doctor'
  ON CONFLICT (user_id) DO UPDATE
  SET organization_id = EXCLUDED.organization_id
  RETURNING doctor_id, user_id
),
demo_patients AS (
  INSERT INTO patients (user_id, organization_id, admitted_at, risk_score, overall_status)
  SELECT id,
         organization_id,
         NOW() - (row_number() OVER (ORDER BY email) * interval '1 day'),
         0.15 + (row_number() OVER (ORDER BY email)::real * 0.06),
         CASE
           WHEN row_number() OVER (ORDER BY email) IN (3, 7, 10) THEN 'critical'::vital_status
           WHEN row_number() OVER (ORDER BY email) IN (2, 5, 8) THEN 'warning'::vital_status
           ELSE 'normal'::vital_status
         END
  FROM demo_users
  WHERE role = 'patient'
  ON CONFLICT (user_id) DO UPDATE
  SET organization_id = EXCLUDED.organization_id,
      admitted_at = EXCLUDED.admitted_at,
      risk_score = EXCLUDED.risk_score,
      overall_status = EXCLUDED.overall_status,
      updated_at = NOW()
  RETURNING id, user_id
),
demo_devices AS (
  INSERT INTO devices (device_id, label, hardware_model, firmware_version, registered_at, meta, battery_level, device_type, connection_status)
  SELECT 'DEMO-DEVICE-' || lpad(gs::text, 3, '0'),
         'Demo Device ' || gs::text,
         'MediPulse SimBand',
         'demo-1.0.0',
         NOW() - (gs * interval '1 day'),
         jsonb_build_object('demo', true, 'seed', 'admin-dashboard'),
         95 - gs,
         'multi_sensor'::device_type_enum,
         CASE WHEN gs <= 8 THEN 'connected' ELSE 'disconnected' END::connection_status_enum
  FROM generate_series(1, 10) AS gs
  ON CONFLICT (device_id) DO UPDATE
  SET label = EXCLUDED.label,
      hardware_model = EXCLUDED.hardware_model,
      firmware_version = EXCLUDED.firmware_version,
      meta = EXCLUDED.meta,
      battery_level = EXCLUDED.battery_level,
      device_type = EXCLUDED.device_type,
      connection_status = EXCLUDED.connection_status,
      updated_at = NOW()
  RETURNING device_id
),
numbered_doctors AS (
  SELECT doctor_id, row_number() OVER (ORDER BY doctor_id) AS rn FROM demo_doctors
),
numbered_patients AS (
  SELECT id AS patient_id, row_number() OVER (ORDER BY id) AS rn FROM demo_patients
),
numbered_devices AS (
  SELECT device_id, row_number() OVER (ORDER BY device_id) AS rn FROM demo_devices
),
seed_care_team AS (
  INSERT INTO care_team (patient_id, doctor_id, relationship, created_at)
  SELECT p.patient_id,
         d.doctor_id,
         CASE WHEN p.rn <= 7 THEN 'primary' ELSE 'consulting' END::care_relationship,
         NOW() - (p.rn * interval '6 hours')
  FROM numbered_patients p
  JOIN numbered_doctors d ON d.rn = p.rn
  ON CONFLICT (doctor_id, patient_id) DO UPDATE
  SET relationship = EXCLUDED.relationship
  RETURNING id
),
seed_assignments AS (
  INSERT INTO patient_device_assignments (patient_id, device_id, valid_from, valid_to)
  SELECT p.patient_id,
         d.device_id,
         NOW() - interval '7 days',
         NULL::timestamptz
  FROM numbered_patients p
  JOIN numbered_devices d ON d.rn = p.rn
  ON CONFLICT (patient_id, device_id) DO UPDATE
  SET valid_from = EXCLUDED.valid_from,
      valid_to = EXCLUDED.valid_to
  RETURNING id
),
seed_notes AS (
  INSERT INTO clinician_notes (patient_id, doctor_id, note, created_at, updated_at)
  SELECT p.patient_id,
         d.doctor_id,
         'Demo weekly review note ' || p.rn::text,
         NOW() - (p.rn * interval '12 hours'),
         NOW()
  FROM numbered_patients p
  JOIN numbered_doctors d ON d.rn = p.rn
  ON CONFLICT (patient_id, doctor_id, note) DO UPDATE
  SET created_at = EXCLUDED.created_at,
      updated_at = NOW()
  RETURNING id
),
seed_requests AS (
  INSERT INTO assign_req (user_id, org_id, notes, role, status, created_at, decided_at)
  SELECT u.id,
         u.organization_id,
         'Demo assignment request ' || (row_number() OVER (ORDER BY u.email))::text,
         u.role,
         CASE
           WHEN row_number() OVER (ORDER BY u.email) <= 4 THEN 'approved'::assign_request_status
           WHEN row_number() OVER (ORDER BY u.email) <= 7 THEN 'pending'::assign_request_status
           ELSE 'rejected'::assign_request_status
         END,
         NOW() - (row_number() OVER (ORDER BY u.email) * interval '8 hours'),
         CASE WHEN row_number() OVER (ORDER BY u.email) <= 7 THEN NOW() - interval '1 hour' ELSE NULL END
  FROM demo_users u
  WHERE u.role IN ('doctor', 'patient')
  ORDER BY u.email
  LIMIT 10
  ON CONFLICT (user_id, org_id, notes) DO UPDATE
  SET role = EXCLUDED.role,
      status = EXCLUDED.status,
      created_at = EXCLUDED.created_at,
      decided_at = EXCLUDED.decided_at
  RETURNING id
),
seed_audit AS (
  INSERT INTO audit_events (ts, user_id, action, action_detail, actor_role, payload)
  SELECT NOW() - (row_number() OVER (ORDER BY u.email) * interval '10 hours'),
         u.id,
         CASE
           WHEN row_number() OVER (ORDER BY u.email) % 3 = 0 THEN 'read_phi'::audit_action_category
           WHEN row_number() OVER (ORDER BY u.email) % 3 = 1 THEN 'login'::audit_action_category
           ELSE 'config_change'::audit_action_category
         END,
         'Demo audit event ' || (row_number() OVER (ORDER BY u.email))::text,
         u.role,
         jsonb_build_object('demo', true, 'email', u.email)
  FROM demo_users u
  ORDER BY u.email
  LIMIT 10
  ON CONFLICT (user_id, action, action_detail) DO UPDATE
  SET ts = EXCLUDED.ts,
      actor_role = EXCLUDED.actor_role,
      payload = EXCLUDED.payload
  RETURNING id
),
seed_runs AS (
  INSERT INTO model_runs (external_run_id, model_name, model_version, started_at, finished_at, metrics, config, dataset_ref, notes)
  SELECT 'demo-risk-run-' || lpad(gs::text, 2, '0'),
         'risk',
         'demo-1.0',
         NOW() - (gs * interval '16 hours'),
         NOW() - (gs * interval '16 hours') + interval '15 minutes',
         jsonb_build_object('auc', 0.80 + gs * 0.01, 'f1', 0.70 + gs * 0.01),
         jsonb_build_object('demo', true, 'window_minutes', 30),
         'demo-admin-seed',
         'Demo model run ' || gs::text
  FROM generate_series(1, 10) AS gs
  ON CONFLICT (external_run_id) DO UPDATE
  SET model_name = EXCLUDED.model_name,
      model_version = EXCLUDED.model_version,
      started_at = EXCLUDED.started_at,
      finished_at = EXCLUDED.finished_at,
      metrics = EXCLUDED.metrics,
      config = EXCLUDED.config,
      dataset_ref = EXCLUDED.dataset_ref,
      notes = EXCLUDED.notes
  RETURNING id
),
seed_predictions AS (
  INSERT INTO model_predictions (device_id, ts, model_name, model_version, prediction_horizon_minutes, risk_score, risk_level, probabilities, extra, influx_point_ref)
  SELECT d.device_id,
         date_trunc('hour', NOW() - ((gs % 7) * interval '1 day') - (gs * interval '1 hour')),
         'risk',
         'demo-1.0',
         30,
         0.20 + gs * 0.05,
         CASE WHEN gs IN (3, 7, 10) THEN 3 WHEN gs IN (2, 5, 8) THEN 2 ELSE 1 END,
         jsonb_build_object('normal', 0.60, 'warning', 0.25, 'critical', 0.15),
         jsonb_build_object('demo', true, 'patient_number', gs),
         'demo-influx-point-' || lpad(gs::text, 2, '0')
  FROM generate_series(1, 10) AS gs
  JOIN numbered_devices d ON d.rn = gs
  ON CONFLICT (device_id, ts, model_name, model_version) DO UPDATE
  SET prediction_horizon_minutes = EXCLUDED.prediction_horizon_minutes,
      risk_score = EXCLUDED.risk_score,
      risk_level = EXCLUDED.risk_level,
      probabilities = EXCLUDED.probabilities,
      extra = EXCLUDED.extra,
      influx_point_ref = EXCLUDED.influx_point_ref
  RETURNING id
),
seed_barrier AS (
  SELECT
    (SELECT count(*) FROM seed_care_team) AS care_team_count,
    (SELECT count(*) FROM seed_assignments) AS assignment_count,
    (SELECT count(*) FROM seed_notes) AS note_count,
    (SELECT count(*) FROM seed_requests) AS request_count,
    (SELECT count(*) FROM seed_audit) AS audit_count,
    (SELECT count(*) FROM seed_runs) AS run_count,
    (SELECT count(*) FROM seed_predictions) AS prediction_count
)
INSERT INTO alerts (device_id, patient_id, ts, pulse, blood_oxygen, temperature, is_falling, is_moving, hr_status, spo2_status, temp_status, reason, acknowledged, created_at)
SELECT d.device_id,
       p.patient_id,
       date_trunc('hour', NOW() - ((gs % 7) * interval '1 day') - ((gs % 24) * interval '1 hour')),
       72 + gs,
       97 - (gs % 5),
       36.5 + ((gs % 6)::real * 0.2),
       gs IN (6, 14),
       gs % 2 = 0,
       CASE WHEN gs IN (4, 11, 18) THEN 'critical'::vital_status WHEN gs % 3 = 0 THEN 'warning'::vital_status ELSE 'normal'::vital_status END,
       CASE WHEN gs IN (5, 12, 19) THEN 'critical'::vital_status WHEN gs % 4 = 0 THEN 'warning'::vital_status ELSE 'normal'::vital_status END,
       CASE WHEN gs IN (6, 13, 20) THEN 'critical'::vital_status WHEN gs % 5 = 0 THEN 'warning'::vital_status ELSE 'normal'::vital_status END,
       'Demo alert ' || gs::text,
       gs % 3 = 0,
       date_trunc('hour', NOW() - ((gs % 7) * interval '1 day') - ((gs % 24) * interval '1 hour'))
FROM generate_series(1, 20) AS gs
CROSS JOIN seed_barrier
JOIN numbered_patients p ON p.rn = ((gs - 1) % 10) + 1
JOIN numbered_devices d ON d.rn = ((gs - 1) % 10) + 1
ON CONFLICT (device_id, patient_id, ts, reason) DO UPDATE
SET pulse = EXCLUDED.pulse,
    blood_oxygen = EXCLUDED.blood_oxygen,
    temperature = EXCLUDED.temperature,
    is_falling = EXCLUDED.is_falling,
    is_moving = EXCLUDED.is_moving,
    hr_status = EXCLUDED.hr_status,
    spo2_status = EXCLUDED.spo2_status,
    temp_status = EXCLUDED.temp_status,
    acknowledged = EXCLUDED.acknowledged,
    created_at = EXCLUDED.created_at;

COMMIT;

-- Verification: expected demo counts and explicit proof that real login users
-- remain outside the demo boundary.
SELECT 'demo users' AS check_name, count(*) AS count
FROM users
WHERE email LIKE '%@demo.medipulse.local';

SELECT 'demo doctors' AS check_name, count(*) AS count
FROM doctor d
JOIN users u ON u.id = d.user_id
WHERE u.email LIKE '%@demo.medipulse.local';

SELECT 'demo patients' AS check_name, count(*) AS count
FROM patients p
JOIN users u ON u.id = p.user_id
WHERE u.email LIKE '%@demo.medipulse.local';

SELECT 'demo devices' AS check_name, count(*) AS count
FROM devices
WHERE device_id LIKE 'DEMO-DEVICE-%';

SELECT 'demo alerts' AS check_name, count(*) AS count
FROM alerts
WHERE device_id LIKE 'DEMO-DEVICE-%';

SELECT 'real users preserved' AS check_name, email, keycloak_sub, role
FROM users
WHERE email IN ('admin@test.com', 'doctor@test.com', 'patient@test.com')
ORDER BY email;
