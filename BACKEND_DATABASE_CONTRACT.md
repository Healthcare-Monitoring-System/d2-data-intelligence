# MediCare — Backend & Database Contract

This document is the single source of truth for anyone building the backend API, database schema, or Socket.IO server for MediCare. Every field name, type, event name, and URL pattern listed here is what the frontend currently expects. **Do not rename anything without coordinating with the frontend team.**

---

## Table of Contents
1. [Environment Variables the Frontend Reads](#1-environment-variables)
2. [Authentication — REST Endpoints](#2-authentication-endpoints)
3. [User / Profile — REST Endpoints](#3-user--profile-endpoints)
4. [Patients — REST Endpoints](#4-patients-endpoints)
5. [Devices — REST Endpoints](#5-devices-endpoints)
6. [Reports — REST Endpoints (Planned)](#6-reports-endpoints-planned)
7. [Database Schema — All Tables / Collections](#7-database-schema)
8. [Socket.IO Real-Time Events](#8-socketio-real-time-events)
9. [Cookies the Frontend Sets & Reads](#9-cookies)
10. [Middleware Route Guard Rules](#10-route-guard-rules)
11. [Vital-Sign Threshold Constants](#11-vital-sign-thresholds)
12. [Alert Severity Levels](#12-alert-severity-levels)
13. [Sample Seed Data](#13-sample-seed-data)
14. [Known Discrepancies & Notes](#14-known-discrepancies--notes)

---

## 1. Environment Variables

The frontend reads these at build/runtime. The backend team must expose matching services at the same addresses (or configure these variables in `.env.local`):

| Variable | Default | Used for |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | `http://localhost:3001/api` | Base URL for all REST calls |
| `NEXT_PUBLIC_SOCKETIO_URL` | `http://localhost:3001` | Socket.IO server root |

---

## 2. Authentication Endpoints

### `POST /api/auth/login`

**Request body (JSON):**
```json
{
  "email": "doctor@test.com",
  "password": "password"
}
```

**Success response `200` (JSON):**
```json
{
  "user": {
    "id": "D001",
    "name": "Dr. Sarah Johnson",
    "email": "doctor@test.com",
    "role": "doctor",
    "avatar": null,
    "specialization": "Cardiology"
  },
  "token": "<jwt-string>"
}
```

**Error response `401` (JSON):**
```json
{ "message": "Invalid email or password." }
```

**Notes:**
- The frontend stores the token in Zustand (`authStore.token`) persisted in `localStorage` under the key `auth-storage`.
- The frontend also expects **two cookies** to be set by the server on login (or sets them client-side itself — see [section 9](#9-cookies)):
  - `auth-token` = JWT value
  - `auth-role` = `"doctor"` | `"patient"` | `"admin"`
- These cookies are read by Next.js middleware for server-side route protection.

---

### `POST /api/auth/logout`

**Request:** No body needed. Bearer token in `Authorization` header (or cookie).

**Success response `200`:**
```json
{ "message": "Logged out." }
```

**Notes:** The frontend clears both cookies on logout and resets Zustand state.

---

### `POST /api/auth/forgot-password`

**Request body (JSON):**
```json
{ "email": "patient@test.com" }
```

**Success response `200`:**
Always `200`, regardless of whether the email exists (**do not reveal user enumeration**).

```json
{ "message": "If that email exists, a reset link has been sent." }
```

---

### `GET /api/auth/me`

Returns the currently authenticated user (token in `Authorization: Bearer <token>` header).

**Success response `200`:**
```json
{
  "id": "D001",
  "name": "Dr. Sarah Johnson",
  "email": "doctor@test.com",
  "role": "doctor",
  "avatar": null,
  "specialization": "Cardiology"
}
```

---

## 3. User / Profile Endpoints

### `PATCH /api/users/:id`

Updates a user's own profile (name, email, avatar). Only provided fields are changed.

**Request body (JSON):**
```json
{
  "name": "Dr. Sarah Johnson",
  "email": "doctor@test.com",
  "avatar": "data:image/jpeg;base64,/9j/..."
}
```

- `avatar` must be a **base64 data URL** string, or `null` to remove the photo.
- Alternatively, accept `multipart/form-data` with an `avatar` file field — the frontend can be updated to use FormData instead if the backend prefers file uploads.

**Success response `200`:** Full updated `User` object (same shape as `/auth/me`).

**Error responses:** `404` if user not found, `403` if trying to update another user's profile.

---

## 4. Patients Endpoints

### `GET /api/patients`

Returns all patients. (Doctor/admin use only — middleware enforces role.)

**Success response `200`:**
```json
[
  {
    "id": "P001",
    "name": "John Doe",
    "email": "john.doe@example.com",
    "age": 45,
    "gender": "male",
    "condition": "Cardiac Monitoring",
    "status": "critical",
    "assignedDoctor": "D001",
    "assignedDoctorName": "Dr. Sarah Johnson",
    "admissionDate": "2026-04-01",
    "roomNumber": "301",
    "contactNumber": "+1 234 567 8900",
    "emergencyContact": {
      "name": "Jane Doe",
      "phone": "+1 234 567 8901",
      "relationship": "Spouse"
    },
    "devices": ["DEV001", "DEV002", "DEV003"],
    "lastUpdated": "2026-04-28T12:00:00.000Z"
  }
]
```

**Field rules:**
- `status`: computed by the backend from latest vitals — `"critical"` | `"warning"` | `"normal"`
- `admissionDate`: ISO date string `YYYY-MM-DD`
- `lastUpdated`: full ISO datetime string
- `emergencyContact`: entire object is optional; omit or set to `null` if none
- `devices`: array of Device ID strings (may be empty `[]`)

---

### `GET /api/patients/:id`

Returns a single patient by ID.

**Success response `200`:** Single `Patient` object (same shape above).
**Error:** `404` if not found.

---

### `GET /api/patients/:id/vitals`

Returns recent vital readings for one patient.

**Success response `200`:**
```json
[
  {
    "timestamp": 1745836800000,
    "temperature": 37.2,
    "spo2": 96,
    "pulse_rate": 88,
    "motion_data": {
      "acc": { "x": 0.02, "y": -0.01, "z": 9.81 },
      "gyro": { "x": 0.0, "y": 0.0, "z": 0.0 }
    },
    "patientId": "P001",
    "deviceId": "DEV001",
    "status": "normal"
  }
]
```

---

## 5. Devices Endpoints

### `GET /api/devices`

Returns all devices.

**Success response `200`:**
```json
[
  {
    "id": "DEV001",
    "type": "heart_rate",
    "name": "Heart Rate Monitor #001",
    "status": "connected",
    "batteryLevel": 85,
    "signalStrength": 92,
    "lastSync": "2026-04-28T11:55:00.000Z",
    "assignedPatient": "P001",
    "firmware": "v2.1.4"
  }
]
```

**`type` enum values:**
```
"heart_rate" | "spo2" | "temperature" | "blood_pressure" | "multi_sensor"
```

**`status` enum values:**
```
"connected" | "disconnected" | "error"
```

---

## 6. Reports Endpoints (Planned)

The frontend has a reports table with these fields. The backend will need:

### `GET /api/reports?patientId=P001`

**Response item shape:**
```json
{
  "id": "RPT001",
  "patientId": "P001",
  "patient": "John Doe",
  "reportType": "Weekly Summary",
  "date": "2026-04-07",
  "size": "2.4 MB",
  "generatedBy": "Dr. Sarah Johnson",
  "downloadUrl": "/api/reports/RPT001/download"
}
```

---

## 7. Database Schema

### Table/Collection: `users`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `VARCHAR(20)` | PK | Format: `D001`, `P001`, `A001` |
| `name` | `VARCHAR(255)` | NOT NULL | Full display name |
| `email` | `VARCHAR(255)` | UNIQUE, NOT NULL | Lowercase |
| `password_hash` | `VARCHAR(255)` | NOT NULL | bcrypt hash |
| `role` | `ENUM('doctor','patient','admin')` | NOT NULL | |
| `avatar` | `TEXT` | nullable | Base64 data URL **or** storage URL |
| `specialization` | `VARCHAR(100)` | nullable | Doctors only |
| `condition` | `VARCHAR(255)` | nullable | Patients only |
| `created_at` | `TIMESTAMP` | NOT NULL | ISO datetime |

> The frontend `User` type uses camelCase. Map DB snake_case → camelCase in the API response layer.

---

### Table/Collection: `patients`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `VARCHAR(20)` | PK | Format: `P001` |
| `name` | `VARCHAR(255)` | NOT NULL | |
| `email` | `VARCHAR(255)` | | |
| `age` | `INT` | NOT NULL | |
| `gender` | `ENUM('male','female','other')` | NOT NULL | |
| `condition` | `VARCHAR(255)` | NOT NULL | Clinical condition label |
| `status` | `ENUM('critical','warning','normal')` | NOT NULL | Derived from vitals |
| `assigned_doctor` | `VARCHAR(20)` | FK → users.id | nullable |
| `assigned_doctor_name` | `VARCHAR(255)` | | Denormalized for performance |
| `admission_date` | `DATE` | NOT NULL | `YYYY-MM-DD` |
| `room_number` | `VARCHAR(20)` | nullable | |
| `contact_number` | `VARCHAR(30)` | nullable | |
| `emergency_contact_name` | `VARCHAR(255)` | nullable | |
| `emergency_contact_phone` | `VARCHAR(30)` | nullable | |
| `emergency_contact_relationship` | `VARCHAR(100)` | nullable | |
| `last_updated` | `TIMESTAMP` | NOT NULL | |

> API response key names (camelCase): `assignedDoctor`, `assignedDoctorName`, `admissionDate`, `roomNumber`, `contactNumber`, `emergencyContact.name`, `emergencyContact.phone`, `emergencyContact.relationship`, `lastUpdated`

---

### Table/Collection: `devices`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `VARCHAR(20)` | PK | Format: `DEV001` |
| `type` | `ENUM('heart_rate','spo2','temperature','blood_pressure','multi_sensor')` | NOT NULL | |
| `name` | `VARCHAR(255)` | NOT NULL | |
| `status` | `ENUM('connected','disconnected','error')` | NOT NULL | |
| `battery_level` | `INT` | nullable | 0–100 |
| `signal_strength` | `INT` | nullable | 0–100 |
| `last_sync` | `TIMESTAMP` | nullable | |
| `assigned_patient` | `VARCHAR(20)` | FK → patients.id, nullable | |
| `firmware` | `VARCHAR(50)` | nullable | |

> API camelCase: `batteryLevel`, `signalStrength`, `lastSync`, `assignedPatient`

---

### Table/Collection: `vitals` (time-series)

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `BIGINT` / `UUID` | PK | Auto-increment or UUID |
| `patient_id` | `VARCHAR(20)` | FK → patients.id | |
| `device_id` | `VARCHAR(20)` | FK → devices.id, nullable | |
| `timestamp` | `BIGINT` | NOT NULL | Unix milliseconds |
| `temperature` | `DECIMAL(4,1)` | NOT NULL | °C |
| `spo2` | `INT` | NOT NULL | % |
| `pulse_rate` | `INT` | NOT NULL | BPM |
| `acc_x` | `DECIMAL(8,4)` | | Accelerometer |
| `acc_y` | `DECIMAL(8,4)` | | |
| `acc_z` | `DECIMAL(8,4)` | | |
| `gyro_x` | `DECIMAL(8,4)` | | Gyroscope |
| `gyro_y` | `DECIMAL(8,4)` | | |
| `gyro_z` | `DECIMAL(8,4)` | | |
| `status` | `ENUM('normal','warning','critical')` | NOT NULL | Computed |

> API response shape nests motion fields: `motion_data.acc.{x,y,z}` and `motion_data.gyro.{x,y,z}` — reconstruct the nested object in the API layer.

---

### Table/Collection: `alerts`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `VARCHAR(50)` | PK | Frontend generates as `alert-{ts}-{rand}` |
| `patient_id` | `VARCHAR(20)` | FK → patients.id | |
| `patient_name` | `VARCHAR(255)` | NOT NULL | Denormalized |
| `message` | `TEXT` | NOT NULL | |
| `severity` | `ENUM('critical','warning','info')` | NOT NULL | |
| `timestamp` | `TIMESTAMP` | NOT NULL | |
| `acknowledged` | `BOOLEAN` | NOT NULL, DEFAULT false | |

---

### Table/Collection: `reports`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `VARCHAR(20)` | PK | Format: `RPT001` |
| `patient_id` | `VARCHAR(20)` | FK → patients.id | |
| `patient_name` | `VARCHAR(255)` | | Denormalized |
| `report_type` | `VARCHAR(100)` | NOT NULL | e.g. "Weekly Summary" |
| `date` | `DATE` | NOT NULL | `YYYY-MM-DD` |
| `size` | `VARCHAR(20)` | | e.g. "2.4 MB" |
| `generated_by` | `VARCHAR(255)` | | Doctor name |
| `file_url` | `TEXT` | nullable | Download URL |

---

### Table/Collection: `audit_logs`

| Column | Type | Constraints | Notes |
|---|---|---|---|
| `id` | `VARCHAR(20)` | PK | |
| `action` | `VARCHAR(255)` | NOT NULL | e.g. "Delete User", "Assign Device" |
| `user_id` | `VARCHAR(20)` | FK → users.id | Who performed it |
| `user_name` | `VARCHAR(255)` | | Denormalized |
| `target` | `VARCHAR(255)` | nullable | Subject of the action |
| `level` | `ENUM('info','warning')` | NOT NULL | |
| `timestamp` | `TIMESTAMP` | NOT NULL | |
| `details` | `TEXT` | nullable | Optional extra info |

---

## 8. Socket.IO Real-Time Events

The frontend connects to the Socket.IO server on `NEXT_PUBLIC_SOCKETIO_URL` (default `http://localhost:3001`).

### Connection auth

Before calling `socket.connect()`, the frontend sets:
```js
socket.auth = { token: "<jwt-token>" }
```
The server should validate this token on the `connection` event.

---

### Events the **server must emit** → frontend listens:

| Event name | Payload shape | Frontend action |
|---|---|---|
| `vital-update` | `VitalUpdate` (see below) | Updates live vitals chart and store |
| `alert` | `AlertPayload` (see below) | Adds alert to alert list; plays sound if `severity === 'critical'` |

**`VitalUpdate` payload** (emitted every ~2 s per patient in mock):
```json
{
  "patientId": "P001",
  "timestamp": 1745836800000,
  "temperature": 37.4,
  "spo2": 95,
  "pulse_rate": 92,
  "motion_data": {
    "acc": { "x": 0.01, "y": -0.02, "z": 9.80 },
    "gyro": { "x": 0.0, "y": 0.0, "z": 0.0 }
  }
}
```

**`AlertPayload` payload:**
```json
{
  "patientId": "P001",
  "patientName": "John Doe",
  "message": "Heart rate exceeded 130 bpm",
  "severity": "critical"
}
```
`severity` values: `"critical"` | `"warning"` | `"info"`

---

### Events the **server may receive** from client (planned, not yet emitted):

| Event name | Payload | Purpose |
|---|---|---|
| `join_room` | `{ roomId: string }` | Subscribe to a patient's live feed |
| `leave_room` | `{ roomId: string }` | Unsubscribe |

> These are defined in `lib/utils/constants.ts` under `SOCKET_EVENTS` but are **not yet implemented** on the client. Build the server to handle them so they are ready when the frontend wires them up.

---

### ⚠️ Event name discrepancy

`lib/utils/constants.ts` defines:
```
VITAL_UPDATE: "vital_update"   ← underscore
NEW_ALERT:    "new_alert"      ← underscore prefix
```

But the actual Socket.IO handler code in `lib/socketio/handlers.ts` listens for:
```
"vital-update"   ← hyphen
"alert"          ← no prefix
```

**The handler code is authoritative.** The server must emit `vital-update` and `alert`. The constants file is outdated.

---

## 9. Cookies

The frontend sets these cookies via `document.cookie` on login and clears them on logout:

| Cookie name | Value | Max-age | SameSite | Read by |
|---|---|---|---|---|
| `auth-token` | JWT string | 86400 s (24 hr) | Lax | Next.js middleware |
| `auth-role` | `"doctor"` \| `"patient"` \| `"admin"` | 86400 s (24 hr) | Lax | Next.js middleware |

The server's `Set-Cookie` response header should set these same cookies so they are available immediately on the first server-rendered request (before any client-side JS runs).

---

## 10. Route Guard Rules

The Next.js middleware (`proxy.ts`) enforces these rules. The backend does not need to re-implement them, but must send the cookies listed above so the middleware has what it needs.

| Condition | Redirect to |
|---|---|
| Not authenticated + any protected route | `/login?from={originalPath}` |
| Authenticated + hitting `/login` or `/forgot-password` | Role home (e.g. `/doctor/dashboard`) |
| Authenticated + hitting `/` (root) | Role home |
| Doctor hitting `/patient/*` or `/admin/*` | `/doctor/dashboard` |
| Patient hitting `/doctor/*` or `/admin/*` | `/patient/dashboard` |
| Admin hitting `/doctor/*` or `/patient/*` | `/admin/dashboard` |

**Role home URLs:**
```
doctor  → /doctor/dashboard
patient → /patient/dashboard
admin   → /admin/dashboard
```

---

## 11. Vital-Sign Thresholds

These are used by the frontend to colour-code readings. The backend's alert-generation logic should use the same values:

| Vital | Warning (yellow) | Critical (red) |
|---|---|---|
| `pulse_rate` | > 100 bpm or < 50 bpm | > 120 bpm or < 40 bpm |
| `spo2` | < 94% | < 90% |
| `temperature` | > 38.0 °C or < 36.0 °C | > 39.0 °C or < 35.5 °C |

---

## 12. Alert Severity Levels

| Value | When to use |
|---|---|
| `"critical"` | Vital crosses critical threshold; plays audio alert on frontend |
| `"warning"` | Vital in warning zone |
| `"info"` | Non-urgent events (device reconnect, scheduled updates, etc.) |

---

## 13. Sample Seed Data

Use this data to pre-populate the development database so it matches what the frontend mocks are currently showing.

### Users / Auth Accounts
| Email | Password | Role | ID | Name |
|---|---|---|---|---|
| `doctor@test.com` | `password` | doctor | D001 | Dr. Sarah Johnson |
| `patient@test.com` | `password` | patient | P001 | John Doe |
| `admin@test.com` | `password` | admin | A001 | Admin User |

### Doctors
| ID | Name | Specialization | Email |
|---|---|---|---|
| D001 | Dr. Sarah Johnson | Cardiology | doctor@test.com |
| D002 | Dr. Michael Chen | Neurology | mchen@test.com |

### Patients
| ID | Name | Age | Condition | Status | Room | Assigned Doctor |
|---|---|---|---|---|---|---|
| P001 | John Doe | 45 | Cardiac Monitoring | critical | 301 | D001 |
| P002 | Mary Smith | 62 | Post-Surgery Recovery | warning | 305 | D001 |
| P003 | Robert Johnson | 38 | Respiratory Monitoring | normal | 210 | D002 |
| P004 | Emily Davis | 29 | Diabetes Management | normal | 412 | D001 |

### Devices
| ID | Type | Assigned Patient | Status | Battery | Signal | Firmware |
|---|---|---|---|---|---|---|
| DEV001 | heart_rate | P001 | connected | 85 | 92 | v2.1.4 |
| DEV002 | spo2 | P001 | connected | 72 | 88 | v1.8.2 |
| DEV003 | temperature | P001 | connected | 91 | 95 | v2.0.1 |
| DEV004 | multi_sensor | P002 | connected | 65 | 78 | v3.2.0 |
| DEV005 | heart_rate | P002 | disconnected | 15 | 0 | v2.1.3 |
| DEV006 | spo2 | P003 | connected | 88 | 90 | v1.8.2 |
| DEV007 | multi_sensor | P004 | connected | 94 | 96 | v3.2.1 |
| DEV008 | temperature | P004 | connected | 78 | 85 | v2.0.1 |

---

## 14. Known Discrepancies & Notes

1. **Socket event name mismatch** — `lib/utils/constants.ts` says `VITAL_UPDATE = "vital_update"` but the handler listens for `"vital-update"`. Use `"vital-update"` and `"alert"` (the handler is authoritative).

2. **`avatar` storage** — The frontend currently sends base64 data URLs (up to ~2 MB after the 2 MB file limit). For production, the backend should store the file in object storage (S3, GCS, etc.) and return a CDN URL. The `User.avatar` field is just a string — the frontend will display either a data URL or an `https://` URL correctly.

3. **`assigned_doctor_name` denormalization** — The frontend reads `patient.assignedDoctorName` directly. The backend should keep this in sync when a doctor's name changes, or compute it as a JOIN and include it in every patient response.

4. **`status` field on Patient** — The frontend displays this field as-is (`critical`/`warning`/`normal`). The backend must compute and store/return this based on the latest vital reading against the thresholds in [section 11](#11-vital-sign-thresholds).

5. **`localStorage` key** — The Zustand persist middleware stores the auth state in `localStorage` under the key `"auth-storage"`. The token inside it is at `auth-storage.state.token`. The backend does not need to interact with this, but be aware it exists for debugging.

6. **All IDs are strings** — Even numeric-looking IDs (`"D001"`, `"P001"`) must be returned as `string`, not `number`.

7. **`motion_data` nesting** — The database stores motion as flat columns (`acc_x`, `acc_y`, etc.) but the API must return the nested object `{ motion_data: { acc: { x, y, z }, gyro: { x, y, z } } }` exactly.
