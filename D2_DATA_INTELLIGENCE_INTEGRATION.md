# D3 → D2 Integration Specification

## Overview

This document describes the **data structures, API contracts, and real-time event formats** that the D3 frontend (System Engineering & Interaction) expects from D2 (Data & Intelligence). D2 is responsible for data ingestion, storage, stream processing, AI/ML anomaly detection, and risk scoring.

---

## 1. Core Data Types

### 1.1 Vital Data (D1 Format — Ingested by D2, Consumed by D3)

This is the raw vital reading format coming from D1 devices. D2 ingests, processes, and forwards these to D3 via Socket.IO or REST.

```typescript
interface D1VitalData {
  timestamp: number;         // Unix epoch ms
  temperature: number;       // °C (expected range: 35.0–40.0)
  spo2: number;              // % (expected range: 85–100)
  pulse_rate: number;        // bpm (expected range: 40–180)
  motion_data: {
    acc: { x: number; y: number; z: number };   // accelerometer (m/s²)
    gyro: { x: number; y: number; z: number };  // gyroscope (rad/s)
  };
}
```

### 1.2 Vital Reading (Enriched — What D3 Expects from D2)

D2 should enrich the raw D1 data with patient association, status classification, and trend analysis before sending to D3.

```typescript
interface VitalReading extends D1VitalData {
  patientId: string;                           // e.g. "P001"
  deviceId?: string;                           // e.g. "DEV001"
  status: 'normal' | 'warning' | 'critical';  // computed by D2
  trend?: 'up' | 'down' | 'stable';           // computed by D2 from recent history
}
```

### 1.3 Vital Thresholds (Used by D3 for UI Color Coding)

D3 currently uses these thresholds for UI display. **D2 should use the same or provide its own thresholds via API** so they stay in sync.

```typescript
const VITAL_THRESHOLDS = {
  pulse_rate: {
    critical: { min: 40, max: 120 },   // below 40 or above 120 = critical
    warning:  { min: 50, max: 100 },   // below 50 or above 100 = warning
  },
  spo2: {
    critical: { min: 90 },             // below 90 = critical
    warning:  { min: 94 },             // below 94 = warning
  },
  temperature: {
    critical: { min: 35.5, max: 39.0 },
    warning:  { min: 36.0, max: 38.0 },
  },
} as const;
```

---

## 2. Patient Data

### 2.1 Patient Object

```typescript
interface Patient {
  id: string;                    // e.g. "P001"
  name: string;
  email: string;
  age: number;
  gender: 'male' | 'female' | 'other';
  condition: string;             // e.g. "Cardiac Monitoring", "Post-Surgery Recovery"
  status: 'critical' | 'warning' | 'normal';  // latest risk status (from D2 scoring)
  assignedDoctor?: string;       // doctor ID, e.g. "D001"
  assignedDoctorName?: string;
  admissionDate: string;         // ISO 8601 date
  roomNumber?: string;
  contactNumber?: string;
  emergencyContact?: {
    name: string;
    phone: string;
    relationship: string;
  };
  devices: string[];             // array of assigned device IDs
  lastUpdated: string;           // ISO 8601 datetime
}
```

### 2.2 Patient Summary (Dashboard Aggregation)

D3 renders summary cards on the doctor dashboard. D2 should provide this aggregation:

```typescript
interface PatientSummary {
  total: number;      // total patients assigned to the doctor
  critical: number;   // count with status "critical"
  warning: number;    // count with status "warning"
  normal: number;     // count with status "normal"
}
```

---

## 3. Alert System

### 3.1 Alert Payload (What D2 Sends to D3)

When D2's anomaly detection identifies an issue, send this to D3 via Socket.IO:

```typescript
interface AlertPayload {
  patientId: string;       // e.g. "P001"
  patientName: string;     // e.g. "John Doe"
  message: string;         // e.g. "Heart rate critically high: 135 bpm"
  severity: 'critical' | 'warning' | 'info';
}
```

D3 automatically adds `id`, `timestamp`, and `acknowledged: false` on receipt.

### 3.2 Stored Alert (D3 Internal)

```typescript
interface LiveAlert {
  id: string;              // auto-generated UUID by D3
  patientId: string;
  patientName: string;
  message: string;
  severity: 'critical' | 'warning' | 'info';
  timestamp: Date;         // auto-set by D3
  acknowledged: boolean;   // default: false
}
```

### 3.3 Expected Alert Examples

| Severity | Example Message |
|----------|----------------|
| `critical` | `"Heart rate critically high: 135 bpm for patient John Doe"` |
| `critical` | `"SpO2 dropped below 92% for patient John Doe"` |
| `warning` | `"Temperature elevated: 38.7°C for patient Mary Smith"` |
| `warning` | `"SpO2 below 94% for patient Robert Johnson"` |
| `info` | `"Vitals stabilised for patient John Doe"` |
| `warning` | `"Unusual motion detected — possible patient discomfort"` |

---

## 4. Socket.IO Real-Time Events

### 4.1 Events D3 Listens For (D2 Must Emit)

| Event Name | Payload | Frequency | Description |
|------------|---------|-----------|-------------|
| `vital-update` | `VitalReading` (see §1.2) | Every 1–2 seconds per patient | Latest vital reading for a patient |
| `alert` | `AlertPayload` (see §3.1) | On anomaly detection | Anomaly/threshold alert |
| `device-status` | `DeviceStatus` (see §5.1) | On status change | Device connection updates |

### 4.2 Connection Details

```typescript
// D3 connects to:
const SOCKET_URL = process.env.NEXT_PUBLIC_SOCKETIO_URL ?? 'http://localhost:3001';

// Connection options:
{
  autoConnect: false,
  reconnection: true,
  reconnectionDelay: 1000,
  reconnectionAttempts: 10,
  auth: { token: '<JWT token>' }  // sent on connect
}
```

### 4.3 Connection Lifecycle Events D3 Handles

| Event | D3 Behavior |
|-------|-------------|
| `connect` | Hides "No connection" banner, marks connected |
| `disconnect` | Shows yellow banner "No internet connection", starts reconnection |
| `connect_error` | Shows reconnection banner, retries up to 10 times |

---

## 5. Device Data

### 5.1 Device Object

```typescript
interface Device {
  id: string;                    // e.g. "DEV001"
  type: 'heart_rate' | 'spo2' | 'temperature' | 'blood_pressure' | 'multi_sensor';
  name: string;                  // e.g. "CardioSense Pro"
  status: 'connected' | 'disconnected' | 'error';
  batteryLevel?: number;         // 0–100
  signalStrength?: number;       // 0–100
  lastSync?: string;             // ISO 8601 datetime
  assignedPatient?: string;      // patient ID
  firmware?: string;             // e.g. "v2.1.0"
}
```

### 5.2 Device Status Update (Real-Time)

```typescript
interface DeviceStatus {
  deviceId: string;
  status: 'connected' | 'disconnected' | 'error';
  lastSeen: number;              // Unix epoch ms
  batteryLevel?: number;
  signalStrength?: number;
}
```

---

## 6. REST API Endpoints D3 Expects

D3 currently uses mock data. When D2 provides real APIs, these are the expected endpoints:

### 6.1 Patient Endpoints

| Method | Endpoint | Description | Response |
|--------|----------|-------------|----------|
| `GET` | `/api/patients` | List patients for current doctor | `{ patients: Patient[] }` |
| `GET` | `/api/patients/:id` | Single patient detail | `Patient` |
| `GET` | `/api/patients/summary` | Dashboard summary counts | `PatientSummary` |

### 6.2 Vital Endpoints

| Method | Endpoint | Query Parameters | Description | Response |
|--------|----------|------------------|-------------|----------|
| `GET` | `/api/patients/:id/vitals` | — | Latest vital reading | `VitalReading` |
| `GET` | `/api/patients/:id/vitals/history` | `hours=24` (default) | Historical vital data | `VitalReading[]` |

### 6.3 Alert Endpoints

| Method | Endpoint | Description | Response |
|--------|----------|-------------|----------|
| `GET` | `/api/alerts` | List recent alerts (newest first) | `LiveAlert[]` |
| `PATCH` | `/api/alerts/:id/acknowledge` | Mark alert acknowledged | `{ success: boolean }` |

### 6.4 Device Endpoints

| Method | Endpoint | Description | Response |
|--------|----------|-------------|----------|
| `GET` | `/api/devices` | List all devices | `Device[]` |
| `GET` | `/api/patients/:id/devices` | Devices for a patient | `Device[]` |

### 6.5 Report Data Endpoints

| Method | Endpoint | Query Parameters | Description | Response |
|--------|----------|------------------|-------------|----------|
| `GET` | `/api/patients/:id/report-data` | `from`, `to` (ISO dates) | Aggregated data for PDF report | See §6.6 |

### 6.6 Report Data Response Format

```typescript
interface ReportData {
  patient: Patient;
  period: { from: string; to: string };
  vitals: {
    pulse_rate:  { avg: number; min: number; max: number; data: VitalDataPoint[] };
    spo2:        { avg: number; min: number; max: number; data: VitalDataPoint[] };
    temperature: { avg: number; min: number; max: number; data: VitalDataPoint[] };
  };
  alerts: LiveAlert[];
  devices: Device[];
}

interface VitalDataPoint {
  timestamp: number;  // Unix epoch ms
  value: number;
}
```

---

## 7. AI/ML Features D3 Can Display

If D2 implements these, D3 can render them:

### 7.1 Risk Score

```typescript
interface RiskScore {
  patientId: string;
  score: number;          // 0–100 (0 = low risk, 100 = critical)
  factors: string[];      // e.g. ["Elevated heart rate", "Declining SpO2 trend"]
  updatedAt: string;      // ISO 8601
}
```

### 7.2 Anomaly Detection Result

```typescript
interface AnomalyDetection {
  patientId: string;
  anomalyType: string;     // e.g. "heart_rate_spike", "spo2_decline"
  confidence: number;      // 0.0–1.0
  detectedAt: string;      // ISO 8601
  description: string;     // human-readable explanation
}
```

### 7.3 Prediction

```typescript
interface VitalPrediction {
  patientId: string;
  vitalType: 'pulse_rate' | 'spo2' | 'temperature';
  predictedValues: VitalDataPoint[];  // future timestamps + values
  confidence: number;                 // 0.0–1.0
  horizon: string;                    // e.g. "1h", "6h", "24h"
}
```

---

## 8. Authentication Token

D3 sends a JWT token with every request. D2 should validate this token (or coordinate with D4 for validation).

```
Authorization: Bearer <token>
```

D3 also sends the token in Socket.IO connection auth:
```typescript
socket.auth = { token: '<JWT token>' };
```

---

## 9. Environment Variables

D3 uses these environment variables to connect to D2 services:

| Variable | Default | Description |
|----------|---------|-------------|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | D2 REST API base URL |
| `NEXT_PUBLIC_SOCKETIO_URL` | `http://localhost:3001` | D2 Socket.IO server URL |

---

## 10. Current Mock Data Summary

D3 currently runs with mock data. Here's what's simulated:

| Entity | Count | IDs |
|--------|-------|-----|
| Patients | 4 | P001–P004 |
| Doctors | 2 | D001, D002 |
| Devices | 8 | DEV001–DEV008 |
| Alert templates | 6 | critical/warning/info |
| Historical reports | 4 | r1–r4 |
| Audit logs | 12 | — |

**Mock vital generation**: Random values within ranges — temperature (36.5–38.5°C), SpO2 (92–100%), pulse rate (60–100 bpm). Updates every 2 seconds per patient (round-robin). Random alerts every 15 seconds.

---

## 11. Summary of What D2 Must Provide

| Priority | Item | Description |
|----------|------|-------------|
| **P0** | Socket.IO `vital-update` event | Real-time vitals every 1–2s per patient |
| **P0** | Socket.IO `alert` event | Anomaly-triggered alerts |
| **P0** | `GET /api/patients` | Patient list with status |
| **P0** | `GET /api/patients/:id/vitals/history` | Historical data for charts |
| **P1** | `GET /api/patients/summary` | Dashboard aggregation |
| **P1** | Socket.IO `device-status` event | Device connection updates |
| **P1** | `GET /api/devices` | Device list with status |
| **P1** | `GET /api/patients/:id/report-data` | Aggregated report data |
| **P2** | Risk scoring API | Risk score per patient |
| **P2** | Anomaly detection results | Confidence + explanation |
| **P2** | Vital predictions | Future trend predictions |
