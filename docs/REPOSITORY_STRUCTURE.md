# Repository structure

```
medical_d2/
├── README.md                 # Onboarding + how to run API/tests
├── requirements.txt          # Python dependencies
├── pyproject.toml            # Package metadata + pytest config
├── .env.example              # Template env vars (no secrets)
├── .gitignore
├── docs/
│   ├── images/               # Architecture diagrams (PNG for README)
│   ├── CONTRIBUTING.md       # Branching and PR rules
│   ├── ARCHITECTURE.md       # System blueprint (keep updated)
│   ├── INTEGRATION_D3.md     # API/event contracts for D3
│   └── REPOSITORY_STRUCTURE.md
├── data/
│   ├── raw/                  # Gitignored large inputs — team uses shared storage or LFS
│   └── processed/            # Generated CSV / parquet for training (default: gitignored; small sample CSV may be committed)
├── configs/                  # YAML/JSON for training and service tuning (optional)
├── notebooks/                # Exploratory analysis — not production code paths
├── scripts/                  # One-off maintenance and dataset build scripts
├── src/d2/                   # Installable Python package (PYTHONPATH=src or pip install -e .)
│   ├── config.py             # Environment-driven settings
│   ├── features/             # Train/serve shared feature logic
│   ├── models/               # Training + inference
│   ├── streaming/            # Kafka worker
│   ├── api/                  # FastAPI service
│   ├── db/                   # Postgres + migrations
│   └── observability/        # Prometheus metrics helpers
├── tests/
│   ├── unit/
│   └── integration/
└── infra/                    # Docker, K8s, Terraform (coordinate with D4)
```

Each Python module begins with a **module docstring** describing TODOs for that area.
