"""
Load trained models and score patient-vital windows.

Two public scoring functions:

  score_window(features, model)
      Uses the MLP checkpoint (current risk level).
      ``features`` is the dict returned by d2.features.vitals_window.build_feature_row.
      Returns structured dict aligned with the D3 contract (INTEGRATION_D3.md).

  score_sequence(raw_history, model, *, age, sex_encoded)
      Uses the LSTM checkpoint (predicted risk level 30 minutes ahead).
      ``raw_history`` is the last ≥60 raw reading dicts from the device history.
      Returns structured dict with future_risk_* keys.

Checkpoint format (saved by training notebooks / train.py):
  torch.save({
      "model_type"  : "mlp" | "lstm",
      "model"       : state_dict,
      "n_classes"   : int,
      # MLP-specific
      "feature_cols": list[str],
      "feat_mean"   : np.ndarray,
      "feat_std"    : np.ndarray,
      # LSTM-specific
      "seq_cols"    : list[str],
      "static_cols" : list[str],
      "seq_mean"    : np.ndarray,
      "seq_std"     : np.ndarray,
      "stat_mean"   : np.ndarray,
      "stat_std"    : np.ndarray,
      "seq_len"     : int,
      "horizon_min" : int,
  }, path)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import torch
from torch import nn

from d2.models.model import RiskLevelLSTM, RiskLevelMLP

log = logging.getLogger(__name__)

_RISK_STATUS: dict[int, str] = {0: "normal", 1: "warning", 2: "critical"}

# MLP feature columns — same order as training (missing ones are filled with 0).
# resp_rate and all rr_* / resp_status columns are excluded: no respiratory sensor in hardware.
_MLP_DEFAULT_FEATURE_COLS: list[str] = [
    "age", "gender_num", "icu_los_at_chart_h",
    "heart_rate", "spo2", "temperature_c",
    "hr_status", "spo2_status", "temp_status", "overall_status",
    "is_anomaly", "risk_score",
    "hr_mean_1h", "hr_std_1h", "hr_trend",
    "spo2_mean_1h", "spo2_std_1h", "spo2_trend",
    "temp_mean_1h", "temp_std_1h", "temp_trend",
    "hospital_expire_flag",
]

# LSTM raw vital columns — resp_rate excluded: no respiratory sensor in hardware.
_LSTM_DEFAULT_SEQ_COLS: list[str] = ["heart_rate", "spo2", "temperature_c"]
_LSTM_DEFAULT_STATIC_COLS: list[str] = ["age", "sex_encoded"]
_LSTM_DEFAULT_SEQ_LEN: int = 60
_LSTM_DEFAULT_HORIZON_MIN: int = 30


@dataclass
class LoadedModel:
    """Container for a loaded checkpoint: module + all metadata needed for inference."""

    module: nn.Module
    model_type: str           # "mlp" | "lstm"
    device: torch.device
    n_classes: int

    # MLP
    feature_cols: list[str] = field(default_factory=list)
    feat_mean: np.ndarray | None = None
    feat_std: np.ndarray | None = None

    # LSTM
    seq_cols: list[str] = field(default_factory=list)
    static_cols: list[str] = field(default_factory=list)
    seq_mean: np.ndarray | None = None
    seq_std: np.ndarray | None = None
    stat_mean: np.ndarray | None = None
    stat_std: np.ndarray | None = None
    seq_len: int = _LSTM_DEFAULT_SEQ_LEN
    horizon_min: int = _LSTM_DEFAULT_HORIZON_MIN


def load_model(checkpoint_path: str, device: str = "cpu") -> LoadedModel:
    """
    Load a checkpoint from disk and return a ready-to-use ``LoadedModel``.

    Detects model type ("mlp" | "lstm") from the checkpoint metadata.
    ``map_location`` is set to ``device`` so checkpoints trained on GPU load
    cleanly on CPU-only machines.
    """
    path = Path(checkpoint_path)
    if not path.exists():
        raise FileNotFoundError(f"Checkpoint not found: {path}")

    dev = torch.device(device)
    payload: dict[str, Any] = torch.load(path, map_location=dev, weights_only=False)

    model_type: str = payload.get("model_type", "mlp")
    n_classes: int = int(payload.get("n_classes", 3))

    if model_type == "lstm":
        seq_cols: list[str] = payload.get("seq_cols", _LSTM_DEFAULT_SEQ_COLS)
        static_cols: list[str] = payload.get("static_cols", _LSTM_DEFAULT_STATIC_COLS)
        seq_len: int = int(payload.get("seq_len", _LSTM_DEFAULT_SEQ_LEN))
        horizon_min: int = int(payload.get("horizon_min", _LSTM_DEFAULT_HORIZON_MIN))

        module = RiskLevelLSTM(
            n_seq_features=len(seq_cols),
            n_stat_features=len(static_cols),
            n_out=n_classes,
        ).to(dev)
        module.load_state_dict(payload["model"])
        module.eval()

        return LoadedModel(
            module=module,
            model_type="lstm",
            device=dev,
            n_classes=n_classes,
            seq_cols=seq_cols,
            static_cols=static_cols,
            seq_mean=_to_np(payload.get("seq_mean")),
            seq_std=_to_np(payload.get("seq_std")),
            stat_mean=_to_np(payload.get("stat_mean")),
            stat_std=_to_np(payload.get("stat_std")),
            seq_len=seq_len,
            horizon_min=horizon_min,
        )

    # Default: MLP
    feature_cols: list[str] = payload.get("feature_cols", _MLP_DEFAULT_FEATURE_COLS)
    module_mlp = RiskLevelMLP(n_in=len(feature_cols), n_out=n_classes).to(dev)
    module_mlp.load_state_dict(payload["model"])
    module_mlp.eval()

    return LoadedModel(
        module=module_mlp,
        model_type="mlp",
        device=dev,
        n_classes=n_classes,
        feature_cols=feature_cols,
        feat_mean=_to_np(payload.get("feat_mean")),
        feat_std=_to_np(payload.get("feat_std")),
    )


def score_window(features: dict[str, Any], model: Any) -> dict[str, Any]:
    """
    Score *current* risk using the MLP model.

    Parameters
    ----------
    features:
        Dict returned by d2.features.vitals_window.build_feature_row.
        Columns not present in the checkpoint feature list are filled with 0.
    model:
        A ``LoadedModel`` returned by ``load_model``, or anything with a
        ``module`` attribute (for forward compatibility).

    Returns
    -------
    Dict with keys: overall_status, risk_level, risk_score, risk_probabilities,
    model_version, model_type.  Aligned with docs/INTEGRATION_D3.md.
    """
    if not isinstance(model, LoadedModel):
        raise TypeError("model must be a LoadedModel returned by load_model()")
    if model.model_type != "mlp":
        raise ValueError(
            f"score_window expects an MLP checkpoint; got model_type='{model.model_type}'. "
            "Use score_sequence() for LSTM models."
        )

    x = _build_mlp_tensor(features, model)
    probs = _forward_probs(model.module, x)
    risk_level = int(np.argmax(probs))
    risk_score = float(0.5 * probs[1] + 1.0 * probs[2])  # 0..1 continuous signal

    return {
        "risk_level": risk_level,
        "overall_status": _RISK_STATUS.get(risk_level, "normal"),
        "risk_score": round(risk_score, 4),
        "risk_probabilities": [round(float(p), 4) for p in probs],
        "model_type": "mlp",
    }


def score_sequence(
    raw_history: list[dict[str, Any]],
    model: Any,
    *,
    age: float | None = None,
    sex_encoded: float | None = None,
) -> dict[str, Any]:
    """
    Score *future* risk (30-minute horizon) using the LSTM model.

    Parameters
    ----------
    raw_history:
        Ordered list of raw reading dicts (at least ``model.seq_len`` entries).
        Each dict must contain the keys in ``model.seq_cols``
        (heart_rate, spo2, temperature_c).
    model:
        A ``LoadedModel`` loaded from an LSTM checkpoint.
    age, sex_encoded:
        Static patient features (optional; default to 0 if missing).

    Returns
    -------
    Dict with keys: future_risk_level, future_overall_status, future_risk_score,
    future_risk_probabilities, horizon_min, model_type.
    """
    if not isinstance(model, LoadedModel):
        raise TypeError("model must be a LoadedModel returned by load_model()")
    if model.model_type != "lstm":
        raise ValueError(
            f"score_sequence expects an LSTM checkpoint; got model_type='{model.model_type}'. "
            "Use score_window() for MLP models."
        )

    if len(raw_history) < model.seq_len:
        raise ValueError(
            f"raw_history has {len(raw_history)} entries; "
            f"LSTM needs at least {model.seq_len} steps."
        )

    # Extract last seq_len readings for the sequential vitals tensor.
    window = raw_history[-model.seq_len :]
    seq_arr = _extract_seq(window, model.seq_cols)         # (seq_len, n_seq)
    stat_arr = np.array(
        [age or 0.0, sex_encoded or 0.0], dtype=np.float32
    )                                                       # (n_stat,)

    # Normalize with training statistics.
    if model.seq_mean is not None and model.seq_std is not None:
        seq_arr = (seq_arr - model.seq_mean) / model.seq_std
    if model.stat_mean is not None and model.stat_std is not None:
        stat_arr = (stat_arr - model.stat_mean) / model.stat_std

    x_seq = torch.from_numpy(seq_arr[np.newaxis]).to(model.device)   # (1, seq, feat)
    x_stat = torch.from_numpy(stat_arr[np.newaxis]).to(model.device)  # (1, stat)

    probs = _forward_probs(model.module, x_seq, x_stat)
    risk_level = int(np.argmax(probs))
    risk_score = float(0.5 * probs[1] + 1.0 * probs[2])

    return {
        "future_risk_level": risk_level,
        "future_overall_status": _RISK_STATUS.get(risk_level, "normal"),
        "future_risk_score": round(risk_score, 4),
        "future_risk_probabilities": [round(float(p), 4) for p in probs],
        "horizon_min": model.horizon_min,
        "model_type": "lstm",
    }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _build_mlp_tensor(features: dict[str, Any], model: LoadedModel) -> torch.Tensor:
    """Convert a feature dict to a normalised float32 tensor for the MLP."""
    row = np.zeros(len(model.feature_cols), dtype=np.float32)
    for i, col in enumerate(model.feature_cols):
        val = features.get(col)
        if val is not None:
            try:
                row[i] = float(val)
            except (TypeError, ValueError):
                # String columns (status labels) can't be cast → stay 0.
                pass

    # Fill NaNs and normalise.
    nan_mask = np.isnan(row)
    if model.feat_mean is not None:
        row[nan_mask] = model.feat_mean[nan_mask]
    if model.feat_mean is not None and model.feat_std is not None:
        row = (row - model.feat_mean) / model.feat_std

    return torch.from_numpy(row[np.newaxis]).to(model.device)  # (1, n_feat)


def _extract_seq(window: list[dict[str, Any]], seq_cols: list[str]) -> np.ndarray:
    """Extract a (seq_len, n_cols) float32 array, forward-filling NaNs."""
    arr = np.zeros((len(window), len(seq_cols)), dtype=np.float32)
    for t, reading in enumerate(window):
        for j, col in enumerate(seq_cols):
            val = reading.get(col) or reading.get(_alias(col))
            try:
                arr[t, j] = float(val) if val is not None else np.nan
            except (TypeError, ValueError):
                arr[t, j] = np.nan

    # Forward-fill NaNs column by column (same as notebook preprocessing).
    for j in range(arr.shape[1]):
        last_valid = 0.0
        for t in range(arr.shape[0]):
            if np.isnan(arr[t, j]):
                arr[t, j] = last_valid
            else:
                last_valid = arr[t, j]

    return arr


def _alias(col: str) -> str:
    """Map training column names to D1 wire names where they differ."""
    return {
        "heart_rate": "pulse_rate",
        "temperature_c": "temperature",
        "sex_encoded": "gender_num",
    }.get(col, col)


@torch.no_grad()
def _forward_probs(module: nn.Module, *tensors: torch.Tensor) -> np.ndarray:
    """Run a forward pass and return class probabilities as a numpy array."""
    module.eval()
    logits = module(*tensors)
    probs = torch.softmax(logits, dim=-1).squeeze(0).cpu().numpy()
    return probs.astype(np.float32)


def _to_np(x: Any) -> np.ndarray | None:
    if x is None:
        return None
    if isinstance(x, np.ndarray):
        return x.astype(np.float32)
    try:
        return np.array(x, dtype=np.float32)
    except Exception:
        return None
