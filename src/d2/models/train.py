"""
Training entrypoint for anomaly / risk models.

TODO (ML track):
  1) Load tabular or windowed data from data/processed/ (or object store).
  2) Use patient- or stay-level splits — never shuffle rows randomly without grouping by patient.
  3) Log metrics (precision/recall, calibration, MEWS agreement if applicable).
  4) Save checkpoint + sidecar JSON: hyperparams, feature list, git commit hash, data manifest.

Suggested invocation (after implementation):
  python -m d2.models.train --config configs/train_anomaly.yaml

TODO (MLOps — optional with Member 2 / Member 5):
  - Add argparse or Hydra for configs; store configs/ in repo.
"""

from __future__ import annotations


def main() -> None:
    """CLI entry — implement training loop and checkpoint export."""
    raise NotImplementedError("Implement training in d2.models.train")


if __name__ == "__main__":
    main()
