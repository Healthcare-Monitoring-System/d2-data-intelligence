# D3 integration contract (D2 → System Engineering & Interaction)

**What to do here**

- Maintain the **single source of truth** for JSON shapes D3 expects from D2: vitals, enriched readings, alerts, summaries, error format.
- When D3 changes a field, update this doc **in the same PR** as the Pydantic models in `src/d2/api/schemas.py`.
- Include example payloads (minimal valid JSON) for manual testing and contract tests.

---

## 1. Live REST contract (D2 → D3)

Base URL for local dev: `http://localhost:8000`. All endpoints are versioned under `/v1`. Response bodies use **snake_case**; D3 maps to its own naming if needed. All timestamps are ISO-8601 UTC.

### 1.1 `GET /v1/devices/{device_id}/latest`

Most recent reading for a single device.

```json
{
  "reading": {
    "device_id": "device_1",
    "ts": "2026-04-27T12:00:00+00:00",
    "pulse": 78,
    "blood_oxygen": 96.04,
    "temperature": 36.6,
    "is_falling": false,
    "is_moving": true,
    "contact_ok": true,
    "hr_status": "normal",
    "spo2_status": "normal",
    "temp_status": "normal",
    "overall_status": "normal",
    "risk_score": null,
    "model_version": "0.1.0"
  }
}
```

`404` if the device has no readings yet.

### 1.2 `GET /v1/devices/{device_id}/history?minutes=60&limit=1000`

Newest-first list of readings within the window.

```json
{
  "items": [ /* VitalReading, see 1.1 */ ],
  "count": 120
}
```

Query params: `minutes` (1..1440, default 60), `limit` (1..10000, default 1000).

### 1.3 `GET /v1/dashboard/summary?minutes=15`

Counts each device by its **most recent** `overall_status` within the window. Used for the doctor dashboard cards.

```json
{
  "normal":   4,
  "warning":  1,
  "critical": 0,
  "unknown":  0,
  "window_minutes": 15
}
```

### 1.4 `GET /v1/alerts?device_id=&limit=50`

Newest-first alerts. `device_id` is optional; omit to get the global feed.

```json
[
  {
    "id": 42,
    "device_id": "device_1",
    "ts": "2026-04-27T12:00:00+00:00",
    "severity": "critical",
    "reason": "spo2=88.0 (critical)",
    "payload": { /* the full VitalReading at the time of trigger */ },
    "acknowledged": false
  }
]
```

### 1.5 `GET /health` and `GET /ready`

Liveness/readiness for D4's load balancer. `/ready` returns `503` if Postgres is unreachable.

### 1.6 Errors

FastAPI default JSON: `{"detail": "..."}` with the appropriate HTTP status (404 for missing device, 422 for query-param validation, 503 for `/ready` when DB is down).

---

## 2. Field meanings (read carefully)

| Field | Meaning |
|------|---------|
| `pulse` | bpm. **`0` means no finger contact** — render as "—" or "no signal", not as a literal 0 bpm. |
| `blood_oxygen` | %. **`0.0` means no finger contact** — same rendering rule. |
| `temperature` | °C. **`~33.88` (or any value < ~35) means probe off body** (ambient reading). The status fields handle this correctly. |
| `contact_ok` | derived: `pulse > 0 AND blood_oxygen > 0`. Use this to gate "show numbers" vs "show no-contact". |
| `is_falling` / `is_moving` | booleans from D1's IMU classifier. `accel`/`gyro` raw axes are not stored. |
| `*_status` | `normal | warning | critical | null`. Null means the underlying vital was not measurable (no contact, etc.). |
| `overall_status` | worst-of the three vital statuses, or the model's verdict if available. |
| `risk_score` | model output (0..1). May be `null` until the ML track ships its checkpoint. |
| `model_version` | from `MODEL_VERSION` env var; lets D3 caption "scored by model X". |

---

## 3. Live event topics (D2 → D3 via D4 socket gateway)

D2 also re-publishes scored events on Kafka topics — D4 / D3 may consume them directly for sub-second push:

- `vitals.scored` — every reading after scoring (same shape as `VitalReading`, plus `created_at`).
- `alerts` — only critical/warning events (same shape as the `Alert` payload above).

D1's raw stream lives on the `pulse-data` topic; D3 should not consume that directly.

---

## 4. Versioning

Prefix paths with `/v1`. Adding a non-breaking field (new optional column) does not require a bump; renaming or removing one does.
