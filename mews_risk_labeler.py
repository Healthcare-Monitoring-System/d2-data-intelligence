"""
MEWS Risk Labeler
=================
Applies Modified Early Warning Score (MEWS) clinical logic to a patient
vitals DataFrame and produces two new columns:

  risk_score  (int, 0-10+)  -- raw MEWS composite score
  risk_level  (int, 0/1/2)  -- 0 = Low, 1 = Medium, 2 = High

Usage
-----
    from mews_risk_labeler import add_mews_risk
    df = add_mews_risk(df)          # df must contain stay_id column
"""

import pandas as pd
import numpy as np


# ---------------------------------------------------------------------------
# Individual MEWS component scorers
# ---------------------------------------------------------------------------

def _score_heart_rate(hr: pd.Series) -> pd.Series:
    """
    <40  -> 2 pts
    41-50 -> 1 pt
    51-100 -> 0 pts
    101-110 -> 1 pt
    111-129 -> 2 pts
    >=130  -> 3 pts
    NaN   -> NaN  (propagated through)
    """
    score = pd.Series(np.nan, index=hr.index)
    score = score.where(hr.isna(), 0)               # default 0 for non-NaN
    score = score.where(hr.isna() | ~(hr >= 101),  score)   # reset for ranges below
    # Apply from most-extreme outward so later assignments don't overwrite
    score[hr.between(51, 100)]  = 0
    score[hr.between(41,  50)]  = 1
    score[hr.between(101, 110)] = 1
    score[hr.between(111, 129)] = 2
    score[hr < 40]              = 2
    score[hr >= 130]            = 3
    return score


def _score_spo2(spo2: pd.Series) -> pd.Series:
    """
    >=95   -> 0 pts
    93-94  -> 1 pt
    90-92  -> 2 pts
    <90    -> 3 pts
    """
    score = pd.Series(np.nan, index=spo2.index)
    score[spo2.notna()]           = 0
    score[spo2 >= 95]             = 0
    score[spo2.between(93, 94.9)] = 1
    score[spo2.between(90, 92.9)] = 2
    score[spo2 < 90]              = 3
    return score


def _score_temperature(temp: pd.Series) -> pd.Series:
    """
    35.0-38.4 -> 0 pts
    <35 or >=38.5 -> 2 pts
    NaN  -> NaN
    """
    score = pd.Series(np.nan, index=temp.index)
    score[temp.notna()]               = 0
    score[temp.between(35.0, 38.4)]   = 0
    score[(temp < 35.0) | (temp >= 38.5)] = 2
    return score


def _score_resp_rate(rr: pd.Series) -> pd.Series:
    """
    9-14   -> 0 pts
    15-20  -> 1 pt
    21-29  -> 2 pts
    >=30   -> 3 pts
    <9 (rare) -> 2 pts  (absent/agonal, treated as abnormal)
    """
    score = pd.Series(np.nan, index=rr.index)
    score[rr.notna()]           = 0
    score[rr.between(9,  14)]   = 0
    score[rr.between(15, 20)]   = 1
    score[rr.between(21, 29)]   = 2
    score[rr >= 30]             = 3
    score[rr < 9]               = 2
    return score


# ---------------------------------------------------------------------------
# Main public function
# ---------------------------------------------------------------------------

def add_mews_risk(df: pd.DataFrame, stay_id_col: str = "stay_id") -> pd.DataFrame:
    """
    Add 'risk_score' and 'risk_level' columns to the DataFrame using MEWS logic.

    Parameters
    ----------
    df : pd.DataFrame
        Must contain: heart_rate, spo2, temperature_c, resp_rate.
        Should also contain stay_id (or pass the column name via stay_id_col)
        for per-stay temperature forward-fill.
    stay_id_col : str
        Column to group by for temperature ffill. Pass None to skip grouping.

    Returns
    -------
    pd.DataFrame
        Original DataFrame with two new columns appended:
          - risk_score  (float, NaN where all vitals are missing)
          - risk_level  (Int8: 0=Low, 1=Medium, 2=High, pd.NA where score is NaN)
    """
    out = df.copy()

    # ------------------------------------------------------------------
    # Step 1: Forward-fill temperature within each ICU stay
    # (carries the last measured value forward for continuous monitoring)
    # ------------------------------------------------------------------
    if stay_id_col and stay_id_col in out.columns:
        out["temperature_c"] = (
            out.groupby(stay_id_col)["temperature_c"]
            .transform(lambda s: s.ffill())
        )
    else:
        out["temperature_c"] = out["temperature_c"].ffill()

    # ------------------------------------------------------------------
    # Step 2: Score each vital component
    # ------------------------------------------------------------------
    hr_pts   = _score_heart_rate(out["heart_rate"])
    spo2_pts = _score_spo2(out["spo2"])
    temp_pts = _score_temperature(out["temperature_c"])
    rr_pts   = _score_resp_rate(out["resp_rate"])

    # ------------------------------------------------------------------
    # Step 3: Sum components -> risk_score
    # A row gets a score only if at least one vital is available.
    # Missing components are treated as 0 (best-case assumption) so the
    # score stays conservative when partial data is present.
    # Rows where ALL four vitals are NaN get NaN as score.
    # ------------------------------------------------------------------
    component_df = pd.DataFrame({
        "hr":   hr_pts,
        "spo2": spo2_pts,
        "temp": temp_pts,
        "rr":   rr_pts,
    })

    all_missing = component_df.isna().all(axis=1)
    out["risk_score"] = component_df.fillna(0).sum(axis=1)
    out.loc[all_missing, "risk_score"] = np.nan

    # ------------------------------------------------------------------
    # Step 4: Map risk_score -> categorical risk_level
    #   0-2  => 0  (Low Risk)
    #   3-4  => 1  (Medium Risk)
    #   5+   => 2  (High Risk)
    # ------------------------------------------------------------------
    def _to_risk_level(score):
        if pd.isna(score):
            return pd.NA
        if score <= 2:
            return 0
        if score <= 4:
            return 1
        return 2

    out["risk_level"] = out["risk_score"].map(_to_risk_level).astype("Int8")

    return out


# ---------------------------------------------------------------------------
# Distribution check helper
# ---------------------------------------------------------------------------

def print_risk_distribution(df: pd.DataFrame) -> None:
    """Print a formatted summary of risk_score and risk_level distributions."""
    label_names = {0: "Low Risk   (0-2)",
                   1: "Medium Risk (3-4)",
                   2: "High Risk  (5+)"}

    print("=" * 50)
    print("  MEWS RISK SCORE  distribution")
    print("=" * 50)
    score_counts = df["risk_score"].value_counts().sort_index()
    for score, count in score_counts.items():
        bar = "#" * int(count / len(df) * 40)
        print(f"  Score {int(score):>2}: {count:>5} rows  {bar}")

    print()
    print("=" * 50)
    print("  MEWS RISK LEVEL  distribution")
    print("=" * 50)
    level_counts = df["risk_level"].value_counts().sort_index()
    total = len(df)
    for lvl, count in level_counts.items():
        pct = count / total * 100
        label = label_names.get(int(lvl), str(lvl))
        bar = "#" * int(pct / 2.5)
        print(f"  [{lvl}] {label:<20}: {count:>5} ({pct:5.1f}%)  {bar}")
    print("=" * 50)

    print("\n  value_counts() output:")
    print(df["risk_level"].value_counts().to_string())


# ---------------------------------------------------------------------------
# Run on training_dataset.csv when executed directly
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import os

    CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "training_dataset.csv")
    print(f"Loading {CSV_PATH} ...")
    df = pd.read_csv(CSV_PATH)

    # Keep only the columns expected by the model + stay_id for ffill grouping
    print(f"Rows loaded  : {len(df):,}")
    print(f"Columns      : {list(df.columns)}\n")

    # Apply MEWS risk labeling
    df = add_mews_risk(df, stay_id_col="stay_id")

    # Show distribution
    print_risk_distribution(df)

    # Save updated CSV
    out_path = os.path.join(os.path.dirname(CSV_PATH), "training_dataset.csv")
    df.to_csv(out_path, index=False)
    print(f"\nSaved updated dataset -> {out_path}")
    print(f"Final shape: {df.shape}")
