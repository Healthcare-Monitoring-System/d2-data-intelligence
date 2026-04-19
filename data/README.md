# Data directory

**What to do here**

- **`raw/`** — immutable or versioned inputs (e.g. MIMIC extracts). Too large for git; use shared drive, DVC, or documented download steps.
- **`processed/`** — training tables (`training_dataset.csv`, parquet windows). Default is gitignored; commit only small **sample** files if graders require a tiny fixture.

**Naming**

- Prefer `processed/training_dataset_v{schema}.csv` when schema changes so ML experiments stay reproducible.

**Privacy**

- Never copy identifiable patient data into this repo. Follow your institution’s data handling policy.
