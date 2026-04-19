"""
Load a trained model and score a single window or batch.

TODO (ML track + API track):
  1) Torch load with map_location; handle missing checkpoint gracefully in dev.
  2) Input must be the same tensor layout as training (use d2.features.vitals_window).
  3) Return structured dict: anomaly_prob or class, risk_level, model_version for logging.

TODO (Production):
  - Optional TorchScript / ONNX for faster load; document tradeoffs.
"""

from __future__ import annotations

from typing import Any


def load_model(checkpoint_path: str, device: str = "cpu") -> Any:
    """Load PyTorch module from checkpoint. Returns nn.Module after implementation."""
    raise NotImplementedError("Implement load_model")


def score_window(features: dict[str, Any], model: Any) -> dict[str, Any]:
    """
    Run inference for one patient-time window.

    Returns keys aligned with D3 contract (see docs/INTEGRATION_D3.md), e.g.:
      status, trend, risk_score, is_anomaly (optional)
    """
    raise NotImplementedError("Implement score_window")
