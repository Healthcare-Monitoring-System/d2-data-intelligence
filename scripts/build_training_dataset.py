"""
Build processed training data from raw extracts under data/raw/ or dataset/.

TODO (Data / Features track):
  1) Implement or move your existing pipeline here so paths are standard:
       raw CSVs → data/processed/training_dataset.csv (or parquet).
  2) Log row counts, time range, and schema version to stdout or a manifest JSON.
  3) Keep vital column names aligned with d2.features and docs/INTEGRATION_D3.md.

Run (after implementation):
  python scripts/build_training_dataset.py

This file is a stub — replace with real logic or delegate to a module under src/d2 if you prefer importable code.
"""

from __future__ import annotations


def main() -> None:
    raise NotImplementedError("Move dataset build implementation into this script or call into src/d2.")


if __name__ == "__main__":
    main()
