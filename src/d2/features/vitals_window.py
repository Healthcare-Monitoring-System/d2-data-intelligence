"""
Rolling-window and threshold-based features on vital signs.

Implemented:
  - build_feature_row(): windowing, 1-hour rolling means, per-vital threshold classification,
    worst-case overall_status (normal / warning / critical) — all aligned with INTEGRATION_D3.md.
  - classify_overall_status(): rule-based worst-of-three vital statuses.
  - Thresholds dataclass: all clinical thresholds in one place; override per-call.

Known gaps (ML track alignment):
  - Rolling std / trend labels not yet computed here — notebooks compute them from the CSV.
    Extend _rolling_means_1h to also return std + trend if the ML model needs them for live scoring.

Do not duplicate this logic inside ML notebooks — import from this module for train/serve parity.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class Thresholds:
    # Heart rate (bpm)
    hr_warning_low: float = 50.0
    hr_warning_high: float = 100.0
    hr_critical_low: float = 40.0
    hr_critical_high: float = 120.0

    # SpO2 (%)
    spo2_warning_low: float = 94.0
    spo2_critical_low: float = 90.0

    # Temperature (C)
    temp_warning_low: float = 36.0
    temp_warning_high: float = 38.0
    temp_critical_low: float = 35.0
    temp_critical_high: float = 39.0


def build_feature_row(
    vitals_history: list[dict[str, Any]],
    *,
    thresholds: Thresholds | None = None,
) -> dict[str, Any]:
    """
    Build one feature row from a chronologically ordered list of raw readings.

    Each reading dict should align with the D1/D2 contract (timestamp, pulse_rate, spo2, temperature, ...).

    Returns:
        Feature dict with keys: device_id, time, age, gender, gender_num,
        heart_rate, spo2, temperature_c, hr_mean_1h, spo2_mean_1h, temp_mean_1h,
        hr_status, spo2_status, temp_status, overall_status.
    """
    if not vitals_history:
        raise ValueError("vitals_history must contain at least 1 reading")

    thresholds = thresholds or Thresholds()

    last = vitals_history[-1]

    # Minimal expected inputs at runtime (per user): time, age, gender, heart_rate, spo2, temperature.
    # We'll pass through what exists and compute the 1h rolling means from history.
    device_id = last.get("device_id") or last.get("deviceId")
    age = last.get("age")
    gender = last.get("gender")
    gender_num = _gender_to_num(gender)

    heart_rate = _to_float_or_none(
        last.get("heart_rate") if "heart_rate" in last else last.get("pulse_rate")
    )
    spo2 = _to_float_or_none(last.get("spo2"))
    temperature_c = _to_float_or_none(
        last.get("temperature_c") if "temperature_c" in last else last.get("temperature")
    )

    means = _rolling_means_1h(vitals_history)

    hr_status = _classify_hr_status(heart_rate, thresholds=thresholds)
    spo2_status = _classify_spo2_status(spo2, thresholds=thresholds)
    temp_status = _classify_temp_status(temperature_c, thresholds=thresholds)

    features: dict[str, Any] = {
        # Identifiers / time
        "device_id": device_id,
        "time": last.get("time") or last.get("timestamp"),
        # Demographics
        "age": age,
        "gender": gender,
        "gender_num": gender_num,
        # Raw vitals
        "heart_rate": heart_rate,
        "spo2": spo2,
        "temperature_c": temperature_c,
        # Rolling means (kept)
        "hr_mean_1h": means.get("hr_mean_1h"),
        "spo2_mean_1h": means.get("spo2_mean_1h"),
        "temp_mean_1h": means.get("temp_mean_1h"),
        # Statuses (available for UI / baseline rules; ML can choose to use or drop)
        "hr_status": hr_status,
        "spo2_status": spo2_status,
        "temp_status": temp_status,
    }

    features["overall_status"] = classify_overall_status(features, thresholds=thresholds)
    return features


def classify_overall_status(
    features: dict[str, Any],
    *,
    thresholds: Thresholds | None = None,
) -> str:
    """
    Map engineered features + raw vitals to overall_status: 'normal' | 'warning' | 'critical'.

    Uses worst-of-three rule across hr_status, spo2_status, temp_status.
    """
    thresholds = thresholds or Thresholds()

    hr = _to_float_or_none(features.get("heart_rate"))
    spo2 = _to_float_or_none(features.get("spo2"))
    temp_c = _to_float_or_none(features.get("temperature_c"))

    statuses = [
        _classify_hr_status(hr, thresholds=thresholds),
        _classify_spo2_status(spo2, thresholds=thresholds),
        _classify_temp_status(temp_c, thresholds=thresholds),
    ]

    if "critical" in statuses:
        return "critical"
    if "warning" in statuses:
        return "warning"
    return "normal"


def _gender_to_num(gender: Any) -> int | None:
    if gender is None:
        return None
    g = str(gender).strip().lower()
    if g in {"f", "female"}:
        return 0
    if g in {"m", "male"}:
        return 1
    return None


def _to_float_or_none(x: Any) -> float | None:
    if x is None:
        return None
    if x == "":
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _classify_hr_status(hr_bpm: float | None, *, thresholds: Thresholds) -> str | None:
    if hr_bpm is None:
        return None
    if hr_bpm < thresholds.hr_critical_low or hr_bpm > thresholds.hr_critical_high:
        return "critical"
    if hr_bpm < thresholds.hr_warning_low or hr_bpm > thresholds.hr_warning_high:
        return "warning"
    return "normal"


def _classify_spo2_status(spo2_pct: float | None, *, thresholds: Thresholds) -> str | None:
    if spo2_pct is None:
        return None
    if spo2_pct < thresholds.spo2_critical_low:
        return "critical"
    if spo2_pct < thresholds.spo2_warning_low:
        return "warning"
    return "normal"


def _classify_temp_status(temp_c: float | None, *, thresholds: Thresholds) -> str | None:
    if temp_c is None:
        return None
    if temp_c < thresholds.temp_critical_low or temp_c > thresholds.temp_critical_high:
        return "critical"
    if temp_c < thresholds.temp_warning_low or temp_c > thresholds.temp_warning_high:
        return "warning"
    return "normal"


def _rolling_means_1h(vitals_history: Iterable[dict[str, Any]]) -> dict[str, float | None]:
    """
    Compute 1-hour rolling means using only data available in the history.

    Strategy:
    - If readings include a parseable `timestamp`, use it as time index.
    - Else if only `time` (HH:MM:SS) is present, interpret it as time-of-day and
      handle midnight wrap by monotonically increasing the timeline.
    """
    import pandas as pd

    rows = list(vitals_history)
    if not rows:
        return {
            "hr_mean_1h": None,
            "spo2_mean_1h": None,
            "temp_mean_1h": None,
        }

    df = pd.DataFrame(rows).copy()

    # Normalize expected columns
    if "temperature_c" not in df.columns and "temperature" in df.columns:
        df["temperature_c"] = df["temperature"]
    if "heart_rate" not in df.columns and "pulse_rate" in df.columns:
        df["heart_rate"] = df["pulse_rate"]

    # Identify a time column
    time_col = None
    for c in ("timestamp", "time"):
        if c in df.columns:
            time_col = c
            break

    if time_col is None:
        # Fallback: treat as evenly spaced, use last up to N points as a proxy (not ideal but safe).
        tail = df.tail(60)
        return {
            "hr_mean_1h": _safe_mean(tail.get("heart_rate")),
            "spo2_mean_1h": _safe_mean(tail.get("spo2")),
            "temp_mean_1h": _safe_mean(tail.get("temperature_c")),
        }

    if time_col == "timestamp":
        ts = pd.to_datetime(df["timestamp"], errors="coerce", utc=False)
    else:
        # Parse HH:MM:SS (or HH:MM). Convert to seconds since midnight.
        td = pd.to_timedelta(df["time"], errors="coerce")
        seconds = td.dt.total_seconds()
        # Monotonicize by adding 24h whenever the clock goes backwards.
        bump = (seconds.diff() < 0).cumsum().fillna(0)
        seconds_mono = seconds + bump * 24 * 3600
        ts = pd.to_datetime(seconds_mono, unit="s", origin="unix", errors="coerce")

    df = df.assign(_ts=ts).dropna(subset=["_ts"]).sort_values("_ts")
    if df.empty:
        return {
            "hr_mean_1h": None,
            "spo2_mean_1h": None,
            "temp_mean_1h": None,
        }

    df = df.set_index("_ts")

    # Ensure expected columns exist; missing ones become all-NaN (mean -> NaN -> None).
    for col in ("heart_rate", "spo2", "temperature_c"):
        if col not in df.columns:
            df[col] = None
        # Coerce to numeric so rolling ops don't choke on "" or other objects.
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Compute rolling 1h means; require at least 1 point.
    roll = df[["heart_rate", "spo2", "temperature_c"]].rolling(
        "1h", min_periods=1
    ).mean()
    last = roll.iloc[-1]

    return {
        "hr_mean_1h": _to_float_or_none(last.get("heart_rate")),
        "spo2_mean_1h": _to_float_or_none(last.get("spo2")),
        "temp_mean_1h": _to_float_or_none(last.get("temperature_c")),
    }


def _safe_mean(series: Any) -> float | None:
    try:
        import pandas as pd

        if series is None:
            return None
        s = pd.to_numeric(series, errors="coerce")
        if s.dropna().empty:
            return None
        return float(s.mean())
    except Exception:
        return None
