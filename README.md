# Medical D2 — Data & Intelligence

Subgroup **D2** for the healthcare monitoring program: vitals feature engineering, **PyTorch** models, **Kafka** streaming, **PostgreSQL** persistence, and a **FastAPI** layer for **D3** dashboards.

## System architecture (D2 in full Group D context)

This diagram shows how **D2 (Data & Intelligence)** sits between **D1** (devices and edge), the **event bus**, **D3** (dashboards and real-time UX), and **D4** (platform, security, and observability). Arrows follow the main path: raw vitals → stream processing → features and models → persistence and APIs → clinicians and operators.

![Healthcare monitoring — D2 Data & Intelligence architecture](docs/images/d2-system-architecture.png)

| Zone | Responsibility |
|------|------------------|
| **D1 — Device & edge** | Wearables / gateway, optional Raspberry Pi, **MQTT**; validates and forwards vitals. |
| **Kafka** | **vitals.raw** → **D2 worker** → **vitals.scored** + **alerts**; decouples producers from consumers. |
| **D2 — This repo** | Stream worker, **feature engine**, **PyTorch** inference, **PostgreSQL**, **FastAPI**; hybrid batch path from the database for retraining and analytics. |
| **D3 — Sys eng & interaction** | Doctor and patient UIs (**Next.js** / **Flutter**), **Socket.IO** or gateway for live alerts. |
| **D4 — Platform & security** | **Docker** / **Kubernetes**, **Keycloak** (OAuth2/OIDC), **Vault**, **Prometheus** / **Grafana**, logs and tracing, **GitOps** (**Argo CD**), **Terraform**, **CI/CD** (**GitHub Actions**). |

For a shorter text-only overview, see **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

## Quick start (local API)

```powershell
cd d:\medical_d2
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -e ".[dev]"
copy .env.example .env
```

Edit **repo-root** `.env`: set **`DATABASE_URL`** for your Postgres host (**Supabase** pooler URI + **`PG_SSL_REQUIRED=true`** are typical). URL-encode special characters in passwords inside the URI.

```powershell
$env:PYTHONPATH = "src"
uvicorn d2.api.app:app --reload --host 0.0.0.0 --port 8000
```

- Open `http://127.0.0.1:8000/docs` for OpenAPI.
- `GET /health` should return `{"status":"ok",...}`.
- `GET /ready` confirms the API can reach the database (`503` → fix `DATABASE_URL` / TLS / network).

Streaming stack (Kafka worker, certs): see **`Kafka stream and database/HOW_TO_RUN.md`**.

## Tests

```powershell
$env:PYTHONPATH = "src"
pytest
```

## Repo layout

See **[docs/REPOSITORY_STRUCTURE.md](docs/REPOSITORY_STRUCTURE.md)** for the full tree and **[docs/CONTRIBUTING.md](docs/CONTRIBUTING.md)** for **branch → PR → main** workflow.

| Path | Purpose |
|------|--------|
| `src/d2/` | Shared Python package (features, models, streaming, api, db) |
| `data/` | Raw / processed datasets (large files gitignored) |
| `scripts/` | Dataset build and maintenance scripts |
| `docs/` | Architecture and **D3 integration contracts** |
| `tests/` | Unit + integration tests |
| `infra/` | Docker / K8s / Terraform (with D4) |

## Team workflow

1. Create a branch: `feature/<area>-<short-description>` (see `docs/CONTRIBUTING.md`).
2. Implement in the folder that matches your track; keep **train/serve** feature logic in `src/d2/features/`.
3. Open a **Pull Request** into `main`; ensure `pytest` and CI pass.
4. Update **`docs/INTEGRATION_D3.md`** whenever request/response JSON changes.

For the shared Docker server workflow, database access, and deployment checks, see **[docs/SERVER_TEAM_GUIDE.md](docs/SERVER_TEAM_GUIDE.md)**.

For the Kubernetes and Argo CD deployment path, see **[docs/KUBERNETES_ARGOCD_GUIDE.md](docs/KUBERNETES_ARGOCD_GUIDE.md)**.

For the command-by-command Droplet setup using k3s and Argo CD, see **[docs/DROPLET_K3S_ARGOCD_RUNBOOK.md](docs/DROPLET_K3S_ARGOCD_RUNBOOK.md)**.

## Who owns what (reminder)

Details: **[docs/MEMBER_ROLES.md](docs/MEMBER_ROLES.md)** (five peer roles).

- **Member 1 — Features** — `src/d2/features/`, `scripts/`, `data/`
- **Member 2 — ML** — `src/d2/models/`
- **Member 3 — Kafka** — `src/d2/streaming/`
- **Member 4 — API + DB** — `src/d2/api/`, `src/d2/db/`, `docs/INTEGRATION_D3.md` (with code changes)
- **Member 5 — CI & observability** — `.github/workflows/`, `src/d2/observability/`, `tests/integration/`

Each module file contains **TODO comments** describing what to implement there.
