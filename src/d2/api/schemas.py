"""
Pydantic request/response models shared by routes.

TODO (API track — Member 4; sync with docs/INTEGRATION_D3.md):
  - Copy field names and enums from docs/INTEGRATION_D3.md (D1VitalData, VitalReading, AlertPayload, PatientSummary).
  - Keep JSON field naming stable (camelCase vs snake_case) — agree with D3 once and document here.
"""

from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Minimal shared schema example — expand for vitals DTOs."""

    status: str


# TODO: class VitalIngestRequest(BaseModel): ...
# TODO: class VitalReadingResponse(BaseModel): ...
