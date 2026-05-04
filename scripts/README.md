# Scripts

**What to do here**

- Place **dataset build** and **one-off data migration** scripts, e.g. `build_training_dataset.py`, `mews_risk_labeler.py`.
- Scripts should be runnable from repo root and read/write under `data/` by default.
- Document each script’s inputs, outputs, and approximate runtime in the script docstring.

Avoid importing heavy ML stacks in scripts used on production servers unless necessary.

## Deployment Bootstrap Scripts

- `d2_server_access.sh`: compact helper for SSH, API tunnels, Postgres shell/tunnel/credentials, and InfluxDB tunnel/credentials on `root@139.59.66.194`.
- `aws_m7i_k3s_argocd_bootstrap.sh`: bootstraps D2 on an AWS EC2 `m7i.large` instance with k3s, Argo CD, repo credentials, Kubernetes secrets, and the Argo CD Application.
