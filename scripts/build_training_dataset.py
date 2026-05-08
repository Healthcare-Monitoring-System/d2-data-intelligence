"""
Build processed training data from raw extracts.

Produces:
  data/processed/training_dataset.csv       — MLP baseline (current risk)
  data/processed/vitaldb_training_dataset.csv — LSTM/VitalDB (future risk, 30 min horizon)

Usage
-----
  # Check what exists and show a summary
  python scripts/build_training_dataset.py

  # Force rebuild from dataset/ raw files (if present)
  python scripts/build_training_dataset.py --rebuild

Source priority for raw data:
  1. dataset/            — raw MIMIC / VitalDB extracts (gitignored; copy locally)
  2. data/raw/           — any other sources the team drops here (gitignored)

If the processed files already exist and --rebuild is not passed, the script
just prints a summary and exits successfully (safe to run in CI as a check).

Extending this script (Features track):
  - Replace the stubs below with real ETL logic.
  - Keep column names aligned with d2.features.vitals_window and docs/INTEGRATION_D3.md.
  - Log row counts, time range, and schema version.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
_MLP_CSV = _REPO_ROOT / "data" / "processed" / "training_dataset.csv"
_LSTM_CSV = _REPO_ROOT / "notebooks" / "models" / "data" / "processed" / "vitaldb_training_dataset.csv"


def _summarise(path: Path) -> str:
    """Return a one-line summary for a CSV file if it exists."""
    if not path.exists():
        return f"  MISSING  {path}"
    try:
        import pandas as pd  # noqa: PLC0415
        df = pd.read_csv(path, nrows=0)
        size_kb = path.stat().st_size // 1024
        # Count rows cheaply without loading the whole file
        with path.open() as f:
            n_rows = sum(1 for _ in f) - 1  # subtract header
        return f"  OK  {path.name} — {n_rows:,} rows × {len(df.columns)} cols ({size_kb} KB)"
    except Exception as exc:
        return f"  ERR  {path.name}: {exc}"


def check() -> bool:
    """Return True if both processed CSVs exist."""
    print("Processed dataset status:")
    ok_mlp = _MLP_CSV.exists()
    ok_lstm = _LSTM_CSV.exists()
    print(_summarise(_MLP_CSV))
    print(_summarise(_LSTM_CSV))
    return ok_mlp and ok_lstm


def rebuild() -> None:
    """
    Rebuild processed datasets from raw sources.

    Implement your ETL logic here.  The expected output column schemas are:

    MLP dataset (training_dataset.csv):
      subject_id, stay_id, time, age, gender, gender_num, icu_los_at_chart_h,
      heart_rate, spo2, temperature_c, resp_rate,
      hr_status, spo2_status, temp_status, resp_status, overall_status,
      is_anomaly, risk_score,
      hr_mean_1h, hr_std_1h, hr_trend,
      spo2_mean_1h, spo2_std_1h, spo2_trend,
      temp_mean_1h, temp_std_1h, temp_trend,
      rr_mean_1h, rr_std_1h, rr_trend,
      hospital_expire_flag, risk_level

    LSTM / VitalDB dataset (vitaldb_training_dataset.csv):
      case_id, t_sec, age, sex_encoded,
      heart_rate, spo2, temperature_c, resp_rate,
      heart_rate_mean_1h, heart_rate_std_1h, heart_rate_trend,
      spo2_mean_1h, spo2_std_1h, spo2_trend,
      temperature_c_mean_1h, temperature_c_std_1h, temperature_c_trend,
      resp_rate_mean_1h, resp_rate_std_1h, resp_rate_trend,
      risk_level
    """
    raw_dirs = [_REPO_ROOT / "dataset", _REPO_ROOT / "data" / "raw"]
    available = [d for d in raw_dirs if d.exists() and any(d.iterdir())]
    if not available:
        print(
            "No raw data found in dataset/ or data/raw/.\n"
            "Copy your MIMIC/VitalDB extracts there and re-run.\n"
            "The pre-built sample CSVs can be used without rebuilding."
        )
        return

    print(f"Raw data found in: {[str(d) for d in available]}")
    print("ETL rebuild not yet implemented.")
    print(
        "Implement rebuild() in this script to convert your raw extracts "
        "into the column schemas documented above, then save to data/processed/."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build or check D2 training datasets.")
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Force rebuild from raw sources (dataset/ or data/raw/).",
    )
    args = parser.parse_args()

    if args.rebuild:
        rebuild()
    else:
        all_ok = check()
        if not all_ok:
            print(
                "\nRun `python scripts/build_training_dataset.py --rebuild` "
                "once raw data is in dataset/ or data/raw/."
            )
            sys.exit(1)


if __name__ == "__main__":
    main()
