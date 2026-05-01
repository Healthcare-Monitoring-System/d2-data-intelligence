"""Report data endpoints — aggregate from Postgres."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query

from d2.api.converters import device_row_to_api, row_to_live_alert, vital_row_to_reading
from d2.api.deps import DbSession
from d2.api.id_utils import format_patient_slug, parse_patient_slug
from d2.api.patient_service import enrich_patient_row
from d2.api.schemas import (
    ReportData,
    ReportPeriod,
    VitalDataPoint,
    VitalStatistics,
    VitalsReport,
)
from d2.db import repository

router = APIRouter()


def _calc_stats(vals: list[float], ts_list: list[int], fallback_ts: int) -> VitalStatistics:
    if not vals:
        return VitalStatistics(
            avg=0.0,
            min=0.0,
            max=0.0,
            data=[VitalDataPoint(timestamp=fallback_ts, value=0.0)],
        )
    pairs = sorted(zip(ts_list, vals), key=lambda x: x[0])
    return VitalStatistics(
        avg=sum(vals) / len(vals),
        min=min(vals),
        max=max(vals),
        data=[VitalDataPoint(timestamp=t, value=float(v)) for t, v in pairs],
    )


@router.get("/patients/{patient_id}/report-data", response_model=ReportData, tags=["reports"])
async def get_report_data(
    patient_id: str,
    session: DbSession,
    from_date: str = Query(..., alias="from", description="Start date (YYYY-MM-DD)"),
    to_date: str = Query(..., alias="to", description="End date (YYYY-MM-DD)"),
) -> ReportData:
    pk = parse_patient_slug(patient_id)

    prow = await repository.fetch_patient_by_id(session, pk)
    if prow is None:
        raise HTTPException(status_code=404, detail=f"Patient {patient_id} not found")
    patient = await enrich_patient_row(session, prow)

    try:
        from_mid = datetime.strptime(from_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        to_exclusive = datetime.strptime(to_date, "%Y-%m-%d").replace(
            tzinfo=timezone.utc
        ) + timedelta(days=1)
    except ValueError as exc:
        raise HTTPException(
            status_code=400, detail="Dates must be in YYYY-MM-DD format"
        ) from exc

    from_ts_ms = int(from_mid.timestamp() * 1000)

    vrows = await repository.fetch_vitals_for_patient_range(
        session, pk, since=from_mid, until=to_exclusive, limit=50_000
    )
    slug = format_patient_slug(pk)

    pulses: list[float] = []
    spo2s: list[float] = []
    temps: list[float] = []
    tss: list[int] = []
    for r in vrows:
        vr = vital_row_to_reading(r, patient_slug=slug)
        tss.append(vr.timestamp)
        pulses.append(vr.pulseRate)
        spo2s.append(vr.spo2)
        temps.append(vr.temperature)

    vitals_report = VitalsReport(
        pulse_rate=_calc_stats(pulses, tss, from_ts_ms),
        spo2=_calc_stats(spo2s, tss, from_ts_ms),
        temperature=_calc_stats(temps, tss, from_ts_ms),
    )

    alert_rows = await repository.list_live_alerts(session, limit=2000)
    patient_alerts: list = []
    for ar in alert_rows:
        d = dict(ar)
        if d.get("patient_id") != pk:
            continue
        ts = d["ts"]
        if isinstance(ts, datetime):
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            ams = int(ts.timestamp() * 1000)
        else:
            continue
        if from_ts_ms <= ams < int(to_exclusive.timestamp() * 1000):
            patient_alerts.append(row_to_live_alert(d))

    device_ids = await repository.fetch_current_devices_for_patient(session, pk)
    cats = await repository.list_device_catalog(session)
    cat_map = {str(c["device_id"]): c for c in cats}
    now = datetime.now(tz=timezone.utc)
    stale_after = timedelta(minutes=15)
    patient_devices = []
    for did in device_ids:
        cr = cat_map.get(did)
        last_seen = await repository.fetch_device_last_seen(session, did)
        if last_seen and last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        recent_ok = bool(last_seen and (now - last_seen) <= stale_after)
        patient_devices.append(
            device_row_to_api(
                device_id=did,
                label=cr.get("label") if cr else None,
                hardware_model=cr.get("hardware_model") if cr else None,
                firmware_version=cr.get("firmware_version") if cr else None,
                last_seen=last_seen,
                assigned_patient_pk=pk,
                recent_ok=recent_ok,
            )
        )

    period = ReportPeriod.model_validate({"from": from_date, "to": to_date})

    return ReportData(
        patient=patient,
        period=period,
        vitals=vitals_report,
        alerts=patient_alerts,
        devices=patient_devices,
    )
