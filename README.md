# Healthcare Monitoring — Training Dataset

This folder contains **`training_dataset.csv`**, a tabular dataset built for **Group D2 (Data & Intelligence)** in a healthcare monitoring capstone: anomaly detection, risk scoring, and time-series modelling aligned with `D2_DATA_INTELLIGENCE_INTEGRATION.md`.

---

## Source data

- **Origin:** [MIMIC-IV Clinical Database Demo 2.2](https://www.kaggle.com/datasets/montassarba/mimic-iv-clinical-database-demo-2-2/data) (Kaggle).
- **Underlying project:** MIMIC-IV on PhysioNet — see `README.txt` and `LICENSE.txt` inside your local `dataset/` copy.
- **Content:** De-identified ICU and hospital tables for a **subset of 100 patients** (demo). We use ICU `chartevents` for vitals, plus `patients`, `admissions`, and `icustays` for context and labels.

> `dataset/` is gitignored in this project and is expected to download it if you want.

---

## How `training_dataset.csv` was created

### Step 1 — Extract sensor-aligned vitals (`build_training_dataset.py`)

The script reads raw CSVs under `dataset/` and writes `training_dataset.csv`.

1. **Vital selection (wearable-aligned)**  
   Only item IDs that map to continuous monitoring–style signals are kept:
   - Heart rate, SpO₂, temperature (°C; °F rows converted to °C), respiratory rate.  
   Blood pressure (systolic/diastolic/mean) is **excluded** because it is not part of the D1 wearable sensor set in the integration spec.

2. **Wide format**  
   Rows are aggregated to **one row per ICU stay × chart time** with vitals in columns.

3. **Plausibility filters**  
   Extreme values outside clinical ranges are set to missing (e.g. SpO₂ outside 50–100%).

4. **Forward fill within `stay_id`**  
   Missing values for the four vitals are **forward-filled per ICU stay** (last known value carried forward), to mimic continuous streams where a sensor does not report every second.

5. **Time column**  
   Full timestamps are reduced to **`time`** (`HH:MM:SS`) only; calendar date is dropped for modelling that focuses on intraday patterns.

6. **Derived features (D2 integration thresholds)**  
   Per-vital `*_status` (`normal` / `warning` / `critical`), `overall_status`, `is_anomaly`, and a **composite `risk_score` (0–100)** using weights in the integration document (HR, SpO₂, temp, RR).  
   **One-hour rolling** means, standard deviations, and coarse **trend** labels are computed per stay.

7. **Outcome label**  
   `hospital_expire_flag` comes from `admissions.csv` (in-hospital mortality for that admission).

Run:

```bash
python build_training_dataset.py
```

---

### Step 2 — MEWS-based target for ML (`mews_risk_labeler.py`)

For supervised models that need a **clinical-style risk target**, we apply a **Modified Early Warning Score (MEWS)** on the same vitals.

- **`risk_score` (MEWS):** Integer sum of subscores for HR, SpO₂, temperature, respiratory rate (typically in the **0–10+** range depending on abnormality).
- **`risk_level`:**  
  - `0` — Low (MEWS 0–2)  
  - `1` — Medium (MEWS 3–4)  
  - `2` — High (MEWS ≥ 5)

Before scoring, **temperature is forward-filled again by `stay_id`** inside `add_mews_risk()` so MEWS uses the most consistent temperature stream.

Running the module as a script reloads `training_dataset.csv`, appends MEWS columns, and saves:

```bash
python mews_risk_labeler.py
```

Or from code:

```python
from mews_risk_labeler import add_mews_risk
df = add_mews_risk(df, stay_id_col="stay_id")
```

**Note:** If you run `mews_risk_labeler.py` after `build_training_dataset.py`, the column named **`risk_score`** reflects **MEWS**, not the earlier 0–100 D2 composite. Use **`risk_level`** (and MEWS `risk_score`) for MEWS-based training; use **`hr_status` / `overall_status` / `is_anomaly`** if you train on the D2 threshold logic instead.

---

## Column overview (typical final file)

| Group | Columns |
|--------|---------|
| IDs & time | `subject_id`, `stay_id`, `time` |
| Patient profile | `age`, `gender`, `gender_num` |
| Context | `icu_los_at_chart_h` |
| Raw vitals | `heart_rate`, `spo2`, `temperature_c`, `resp_rate` |
| D2-style labels | `hr_status`, `spo2_status`, `temp_status`, `resp_status`, `overall_status`, `is_anomaly` |
| Scores | `risk_score` (MEWS after MEWS step), rolling `*_mean_1h`, `*_std_1h`, `*_trend` |
| ML target (MEWS) | `risk_level` |
| Outcome | `hospital_expire_flag` |

Exact column list may change slightly if you regenerate without the MEWS step.

---

## Files in this folder

| File | Role |
|------|------|
| `dataset/` | Raw MIMIC-IV demo tables (local only; ignored by Git via `.gitignore`). |
| `build_training_dataset.py` | Builds `training_dataset.csv` from `dataset/`. |
| `mews_risk_labeler.py` | Adds MEWS `risk_score` and `risk_level`. |
| `training_dataset.csv` | Model-ready table. |
| `D2_DATA_INTELLIGENCE_INTEGRATION.md` | API and threshold contract for D2 ↔ D3. |

If you clone this repository, download/extract the MIMIC-IV demo data into `dataset/` before running the scripts.

---

## Limitations

- **Demo subset (~100 patients):** Results do not generalise to full MIMIC-IV or real deployment without validation.
- **ICU vs wearable:** Data are ICU charted vitals, not true wearable traces; alignment is for coursework and prototyping.
- **Labels:** MEWS and D2 thresholds are **simplified rules**; they are not a substitute for clinical decision support validation.

---

## Citation

If you publish or submit coursework, cite MIMIC-IV / PhysioNet per the license in `dataset/LICENSE.txt` and the dataset DOI given in `dataset/README.txt`.
