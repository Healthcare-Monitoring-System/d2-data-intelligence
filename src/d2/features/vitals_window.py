"""
Rolling-window and threshold-based features on vital signs.

TODO (Features track + ML track agreement):
  1) Match the logic used to build `training_dataset.csv` (rolling means, std, trend labels).
  2) Define a fixed-size input: e.g. last N readings per vital, or last T minutes resampled.
  3) Implement pure functions: (history: DataFrame or list of readings) -> feature dict / np.ndarray.
  4) Add unit tests in tests/unit/ with synthetic windows (known HR/SpO2 -> expected trend).

TODO (Integration with D3):
  - Align status / trend enums with docs/INTEGRATION_D3.md (normal | warning | critical).

Do not duplicate this logic inside the ML notebook — import from this module for train/serve parity.
"""

from __future__ import annotations

from typing import Any


def build_feature_row(vitals_history: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Build one feature row from a chronologically ordered list of raw readings.

    Each reading dict should align with the D1/D2 contract (timestamp, pulse_rate, spo2, temperature, ...).

    Raises:
        NotImplementedError: until the Features track implements this.
    """
    raise NotImplementedError(
        "Implement build_feature_row() and wire to training CSV column semantics."
    )


def classify_overall_status(features: dict[str, Any]) -> str:
    """
    Map engineered features + raw vitals to overall_status: 'normal' | 'warning' | 'critical'.

    TODO: Port rules from dataset build scripts or clinical thresholds agreed with stakeholders.
    """
    raise NotImplementedError("Implement classify_overall_status for rule-based baselines and UI sync.")
