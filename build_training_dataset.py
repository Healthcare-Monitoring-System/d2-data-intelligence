"""
MIMIC-IV Demo -> Healthcare Monitoring Training Dataset Builder
===============================================================
Group D2 - Data & Intelligence

Produces: training_dataset.csv

Each row = one sensor snapshot for a patient ICU stay, enriched with:
  - patient demographics (age, gender)
  - elapsed ICU time at that reading
  - per-vital status: normal / warning / critical
  - overall_status  (worst of HR / SpO2 / Temp / RR)
  - is_anomaly       (1 if any vital outside normal range)
  - risk_score       (0-100, composite)
  - 1-hour rolling statistics + trend for all 4 sensor vitals
  - in-hospital mortality flag (outcome label)

Sensor vitals only (from D1 wearable):
  heart_rate (bpm), spo2 (%), temperature_c (degC), resp_rate (insp/min)

Missing vital values are forward-filled within each ICU stay,
mirroring continuous wearable monitoring (last-known-value carry-forward).

Threshold definitions mirror D2_DATA_INTELLIGENCE_INTEGRATION.md section 1.3:
  pulse_rate  : warning  50-100 bpm   |  critical <40 or >120 bpm
  spo2        : warning  <94 %        |  critical <90 %
  temperature : warning  36.0-38.0 C  |  critical <35.5 or >39.0 C
  resp_rate   : warning  <10 or >30   |  critical <6 or >40 insp/min
"""

import warnings
import pandas as pd
import numpy as np
import os

warnings.filterwarnings("ignore", category=FutureWarning)

# --- Paths -------------------------------------------------------------------
BASE    = os.path.dirname(os.path.abspath(__file__))
DATASET = os.path.join(BASE, "dataset")
OUT_CSV = os.path.join(BASE, "training_dataset.csv")

# --- Sensor vital item IDs (MIMIC-IV ICU d_items) ----------------------------
# Only vitals measurable by D1 wearable sensors.
# Blood pressure (sbp/dbp/mbp) requires a separate cuff -> excluded.
VITAL_ITEMS = {
    220045: "heart_rate",     # bpm
    220277: "spo2",           # %
    223762: "temperature_c",  # degC
    223761: "temperature_f",  # degF  (converted to degC below)
    220210: "resp_rate",      # insp/min
}

SENSOR_VITALS = ["heart_rate", "spo2", "temperature_c", "resp_rate"]

# --- Plausibility bounds (hard outlier removal) ------------------------------
VITAL_BOUNDS = {
    "heart_rate":    (10,  300),
    "spo2":          (50,  100),
    "temperature_c": (25,   45),
    "resp_rate":     (1,    80),
}

# --- Threshold classifiers (from D2 integration spec sec 1.3) ----------------
def classify_hr(v):
    if pd.isna(v):          return np.nan
    if v < 40 or v > 120:   return "critical"
    if v < 50 or v > 100:   return "warning"
    return "normal"

def classify_spo2(v):
    if pd.isna(v): return np.nan
    if v < 90:     return "critical"
    if v < 94:     return "warning"
    return "normal"

def classify_temp(v):
    if pd.isna(v):             return np.nan
    if v < 35.5 or v > 39.0:  return "critical"
    if v < 36.0 or v > 38.0:  return "warning"
    return "normal"

def classify_rr(v):
    if pd.isna(v):          return np.nan
    if v < 6  or v > 40:    return "critical"
    if v < 10 or v > 30:    return "warning"
    return "normal"

STATUS_ORDER = {"normal": 0, "warning": 1, "critical": 2}

def worst_status(*statuses):
    valid = [s for s in statuses if isinstance(s, str)]
    if not valid:
        return np.nan
    return max(valid, key=lambda s: STATUS_ORDER.get(s, 0))

def risk_score_row(row):
    """
    Composite risk score 0-100.
    Weights: HR 30%, SpO2 35%, Temp 20%, RR 15%.
    Each vital contributes: normal=0, warning=40, critical=100.
    """
    weights   = {"hr_status": 0.30, "spo2_status": 0.35,
                 "temp_status": 0.20, "resp_status": 0.15}
    score_map = {"normal": 0, "warning": 40, "critical": 100}
    total, w_sum = 0.0, 0.0
    for col, w in weights.items():
        val = row.get(col)
        if isinstance(val, str) and val in score_map:
            total += score_map[val] * w
            w_sum += w
    return round(total / w_sum, 1) if w_sum > 0 else np.nan


# =============================================================================
# 1. Load source tables
# =============================================================================
print("Loading source tables ...")

patients = pd.read_csv(
    os.path.join(DATASET, "hosp", "patients.csv"),
    usecols=["subject_id", "gender", "anchor_age"]
)
patients.rename(columns={"anchor_age": "age"}, inplace=True)
patients["age"] = patients["age"].clip(upper=90)

admissions = pd.read_csv(
    os.path.join(DATASET, "hosp", "admissions.csv"),
    usecols=["hadm_id", "hospital_expire_flag"]
)

icustays = pd.read_csv(
    os.path.join(DATASET, "icu", "icustays.csv"),
    parse_dates=["intime"],
    usecols=["hadm_id", "stay_id", "intime"]
)

print(f"  patients   : {len(patients):>6,} rows")
print(f"  admissions : {len(admissions):>6,} rows")
print(f"  icustays   : {len(icustays):>6,} rows")


# =============================================================================
# 2. Load & filter chartevents (sensor vitals only)
# =============================================================================
print("\nLoading chartevents ...")

chart = pd.read_csv(
    os.path.join(DATASET, "icu", "chartevents.csv"),
    usecols=["subject_id", "hadm_id", "stay_id", "charttime", "itemid", "valuenum"],
    dtype={"subject_id": "int32", "hadm_id": "int32",
           "stay_id": "int32", "itemid": "int32"},
    parse_dates=["charttime"],
    low_memory=False,
)

chart = chart[chart["itemid"].isin(VITAL_ITEMS)].copy()
chart["vital"] = chart["itemid"].map(VITAL_ITEMS)

# Convert degF -> degC and merge into temperature_c
temp_f_mask = chart["vital"] == "temperature_f"
chart.loc[temp_f_mask, "valuenum"] = (chart.loc[temp_f_mask, "valuenum"] - 32) * 5 / 9
chart.loc[temp_f_mask, "vital"] = "temperature_c"

# One reading per (stay_id, charttime, vital) - prefer directly charted value
chart = chart.sort_values("vital")
chart = chart.drop_duplicates(subset=["stay_id", "charttime", "vital"], keep="last")

print(f"  vital rows : {len(chart):>8,}")


# =============================================================================
# 3. Pivot wide  (one row per stay_id x charttime)
# =============================================================================
print("\nPivoting vitals wide ...")

vitals_wide = chart.pivot_table(
    index=["subject_id", "hadm_id", "stay_id", "charttime"],
    columns="vital",
    values="valuenum",
    aggfunc="mean",
).reset_index()
vitals_wide.columns.name = None

# Ensure all sensor vital columns are present
for col in SENSOR_VITALS:
    if col not in vitals_wide.columns:
        vitals_wide[col] = np.nan

print(f"  wide rows  : {len(vitals_wide):>8,}")

# Hard outlier removal
for col, (lo, hi) in VITAL_BOUNDS.items():
    vitals_wide.loc[~vitals_wide[col].between(lo, hi), col] = np.nan


# =============================================================================
# 4. Forward-fill vitals within each ICU stay (continuous monitoring carry-forward)
# =============================================================================
print("Forward-filling vitals within each ICU stay ...")

vitals_wide.sort_values(["stay_id", "charttime"], inplace=True)
vitals_wide[SENSOR_VITALS] = (
    vitals_wide.groupby("stay_id")[SENSOR_VITALS]
    .transform(lambda s: s.ffill())
)

# Drop rows where every sensor vital is still NaN (before the first reading)
vitals_wide.dropna(subset=SENSOR_VITALS, how="all", inplace=True)
vitals_wide.reset_index(drop=True, inplace=True)

print(f"  rows after ffill : {len(vitals_wide):>8,}")
for col in SENSOR_VITALS:
    pct = vitals_wide[col].notna().mean() * 100
    print(f"    {col:<18}: {pct:.1f}% non-null")


# =============================================================================
# 5. Merge demographics & compute elapsed ICU time
# =============================================================================
print("\nMerging demographics ...")

df = vitals_wide.merge(patients[["subject_id", "gender", "age"]],
                       on="subject_id", how="left")
df = df.merge(admissions[["hadm_id", "hospital_expire_flag"]],
              on="hadm_id", how="left")
df = df.merge(icustays[["stay_id", "intime"]], on="stay_id", how="left")

df["icu_los_at_chart_h"] = (
    (df["charttime"] - df["intime"]).dt.total_seconds() / 3600
).round(2)

df["gender_num"] = (df["gender"] == "M").astype("Int8")
df.drop(columns=["hadm_id", "intime"], inplace=True)


# =============================================================================
# 6. Status classification & risk scoring
# =============================================================================
print("Computing status labels and risk scores ...")

df["hr_status"]   = df["heart_rate"].map(classify_hr)
df["spo2_status"] = df["spo2"].map(classify_spo2)
df["temp_status"] = df["temperature_c"].map(classify_temp)
df["resp_status"] = df["resp_rate"].map(classify_rr)

df["overall_status"] = df.apply(
    lambda r: worst_status(r["hr_status"], r["spo2_status"],
                           r["temp_status"], r["resp_status"]), axis=1
)
df["is_anomaly"] = (df["overall_status"].isin(["warning", "critical"])).astype("Int8")
df["risk_score"]  = df.apply(risk_score_row, axis=1)


# =============================================================================
# 7. Rolling 1-hour features per ICU stay (mean, std, trend)
# =============================================================================
print("Computing rolling 1-hour features ...")

df.sort_values(["stay_id", "charttime"], inplace=True)
df.set_index("charttime", inplace=True)

ROLL_MAP = {
    "heart_rate":    "hr",
    "spo2":          "spo2",
    "temperature_c": "temp",
    "resp_rate":     "rr",
}

def _trend(series):
    """Linear slope over window -> 'up' / 'down' / 'stable'."""
    vals = series.dropna()
    if len(vals) < 2:
        return 0
    slope = np.polyfit(np.arange(len(vals)), vals.values, 1)[0]
    if slope >  0.05: return  1
    if slope < -0.05: return -1
    return 0

def rolling_features(group):
    g = group.copy()
    for col, short in ROLL_MAP.items():
        r = g[col].rolling("1h", min_periods=1)
        g[f"{short}_mean_1h"] = r.mean().round(2)
        g[f"{short}_std_1h"]  = r.std().round(2)
        g[f"{short}_trend"] = (
            g[col]
            .rolling("1h", min_periods=2)
            .apply(lambda s: _trend(pd.Series(s)), raw=False)
            .map({1: "up", -1: "down", 0: "stable"})
        )
    return g

df = df.groupby("stay_id", group_keys=False).apply(rolling_features)
df.reset_index(inplace=True)   # restores charttime from index


# =============================================================================
# 8. Time-only column (strip date, keep HH:MM:SS)
# =============================================================================
df["time"] = df["charttime"].dt.strftime("%H:%M:%S")
df.drop(columns=["charttime"], inplace=True)


# =============================================================================
# 9. Final column selection & export
# =============================================================================
print("Finalising dataset ...")

COLUMNS = [
    # Identifiers
    "subject_id", "stay_id", "time",
    # Patient profile (from registration, not sensor)
    "age", "gender", "gender_num",
    # Elapsed ICU time (computable from admission + device timestamp)
    "icu_los_at_chart_h",
    # Sensor vitals (forward-filled within stay)
    "heart_rate", "spo2", "temperature_c", "resp_rate",
    # Per-vital status labels
    "hr_status", "spo2_status", "temp_status", "resp_status",
    # Aggregate labels
    "overall_status", "is_anomaly", "risk_score",
    # Rolling 1-hour features
    "hr_mean_1h",   "hr_std_1h",   "hr_trend",
    "spo2_mean_1h", "spo2_std_1h", "spo2_trend",
    "temp_mean_1h", "temp_std_1h", "temp_trend",
    "rr_mean_1h",   "rr_std_1h",   "rr_trend",
    # Outcome label (supervised learning target)
    "hospital_expire_flag",
]

final_cols = [c for c in COLUMNS if c in df.columns]
df_out = df[final_cols].copy()

df_out.sort_values(["subject_id", "stay_id", "icu_los_at_chart_h"], inplace=True)
df_out.reset_index(drop=True, inplace=True)

df_out.to_csv(OUT_CSV, index=False)


# =============================================================================
# 10. Summary report
# =============================================================================
print("\n" + "=" * 60)
print("  DATASET SUMMARY")
print("=" * 60)
print(f"  Output file      : {OUT_CSV}")
print(f"  Total rows       : {len(df_out):,}")
print(f"  Columns          : {len(df_out.columns)}")
print(f"  Unique patients  : {df_out['subject_id'].nunique()}")
print(f"  Unique ICU stays : {df_out['stay_id'].nunique()}")
print()
print("  Sensor vital coverage after ffill (non-null %):")
for v in SENSOR_VITALS:
    pct = df_out[v].notna().mean() * 100
    print(f"    {v:<18}: {pct:.1f}%")
print()
print("  overall_status distribution:")
print(df_out["overall_status"].value_counts(dropna=False).to_string())
print()
print("  is_anomaly distribution:")
print(df_out["is_anomaly"].value_counts(dropna=False).to_string())
print()
print("  hospital_expire_flag (mortality):")
print(df_out["hospital_expire_flag"].value_counts(dropna=False).to_string())
print()
print("  Columns in output:")
for c in df_out.columns:
    print(f"    {c}")
print("=" * 60)
print("Done.")
