# Configuration files

**What to do here**

- Training: learning rate, batch size, label column name, paths to `data/processed/...`.
- Inference: thresholds, window sizes, optional A/B flags.
- Prefer YAML or TOML; **never** put secrets in configs committed to git — use environment variables.

Example files to add later:

- `train_anomaly.yaml`
- `worker_kafka.yaml`
