from __future__ import annotations

from d2.features.vitals_window import Thresholds, build_feature_row, classify_overall_status


def test_build_feature_row_rolls_means_from_time_only() -> None:
    history = [
        {
            "device_id": "dev-1",
            "time": "14:00:00",
            "age": 50,
            "gender": "F",
            "heart_rate": 80,
            "spo2": 98,
            "temperature": 37.0,
        },
        {
            "device_id": "dev-1",
            "time": "14:30:00",
            "age": 50,
            "gender": "F",
            "heart_rate": 100,
            "spo2": 96,
            "temperature": 37.2,
        },
    ]

    row = build_feature_row(history)
    assert row["device_id"] == "dev-1"
    assert row["gender_num"] == 0
    assert row["heart_rate"] == 100.0
    assert row["spo2"] == 96.0
    assert row["temperature_c"] == 37.2

    # With only two points within 1 hour, the rolling mean should be their average.
    assert row["hr_mean_1h"] == 90.0
    assert row["spo2_mean_1h"] == 97.0
    assert row["temp_mean_1h"] == 37.1


def test_build_feature_row_handles_missing_values() -> None:
    history = [
        {"time": "10:00:00", "age": 20, "gender": "M", "heart_rate": "", "spo2": 99, "temperature": 36.8},
        {"time": "10:10:00", "age": 20, "gender": "M", "heart_rate": 70, "spo2": "", "temperature": 36.8},
    ]
    row = build_feature_row(history)

    assert row["gender_num"] == 1
    assert row["heart_rate"] == 70.0
    assert row["spo2"] is None

    # Mean should ignore missing values when possible.
    assert row["hr_mean_1h"] == 70.0
    assert row["spo2_mean_1h"] == 99.0


def test_build_feature_row_accepts_pulse_rate_alias() -> None:
    history = [
        {"time": "09:00:00", "age": 33, "gender": "F", "pulse_rate": 60, "spo2": 99, "temperature_c": 36.7},
        {"time": "09:10:00", "age": 33, "gender": "F", "pulse_rate": 80, "spo2": 98, "temperature_c": 36.8},
    ]
    row = build_feature_row(history)
    assert row["heart_rate"] == 80.0
    assert row["hr_mean_1h"] == 70.0


def test_classify_overall_status_warning_and_critical() -> None:
    t = Thresholds()

    assert (
        classify_overall_status({"heart_rate": 110, "spo2": 98, "temperature_c": 37.0}, thresholds=t)
        == "warning"
    )
    assert (
        classify_overall_status({"heart_rate": 80, "spo2": 85, "temperature_c": 37.0}, thresholds=t)
        == "critical"
    )

