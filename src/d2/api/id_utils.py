"""Parse stable patient/device IDs exposed to D3 (e.g. P001)."""


from fastapi import HTTPException


def parse_patient_slug(patient_slug: str) -> int:
    """Accept `P007`, `007`, or `7` → internal numeric patient id."""
    s = patient_slug.strip()
    if not s:
        raise HTTPException(status_code=400, detail="invalid patient id")
    upper = s.upper()
    if upper.startswith("P") and upper[1:].isdigit():
        return int(upper[1:])
    if s.isdigit():
        return int(s)
    raise HTTPException(status_code=400, detail=f"invalid patient id: {patient_slug!r}")


def format_patient_slug(patient_pk: int) -> str:
    """Format DB primary key for API clients (matches legacy P001 style)."""
    return f"P{patient_pk:03d}"
