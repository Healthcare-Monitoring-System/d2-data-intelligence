# D3 integration contract (D2 → System Engineering & Interaction)

**What to do here**

- Maintain the **single source of truth** for JSON shapes D3 expects from D2: vitals, enriched readings, alerts, patient summaries, error format.
- When D3 changes a field, update this doc **in the same PR** as the Pydantic models in `src/d2/api/schemas.py`.
- Include example payloads (minimal valid JSON) for manual testing and contract tests.

## Starter types (extend in this file)

Document interfaces such as:

- Raw vital payload from D1 (timestamps, `pulse_rate`, `spo2`, `temperature_c`, …)
- Enriched `VitalReading` with `patientId`, `status`, `trend`, scores
- `AlertPayload` for real-time notification path (Socket.IO gateway may live in D3 or a shared service)
- `PatientSummary` counts for doctor dashboard

Paste concrete TypeScript interfaces or OpenAPI fragments from the D3 repo when available.

## Versioning

Prefix paths or headers with API version, e.g. `/v1/...`, and bump when breaking changes occur.
