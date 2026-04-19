# Scripts

**What to do here**

- Place **dataset build** and **one-off data migration** scripts, e.g. `build_training_dataset.py`, `mews_risk_labeler.py`.
- Scripts should be runnable from repo root and read/write under `data/` by default.
- Document each script’s inputs, outputs, and approximate runtime in the script docstring.

Avoid importing heavy ML stacks in scripts used on production servers unless necessary.
