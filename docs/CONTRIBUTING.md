# Contributing (D2 subgroup)

## Branching

- **Default branch:** `main` — always deployable or clearly tagged as pre-release; protect with PR reviews if your org supports it.
- **Feature branches:** `feature/<area>-<short-description>`  
  Examples: `feature/kafka-consumer`, `feature/mews-model`, `feature/api-vitals-ingest`
- **Fix branches:** `fix/<issue>-<short-description>`

Work in your branch; open a **Pull Request** into `main` when the slice is coherent (tests pass, docs updated if contracts change).

## Code ownership (suggested)

| Area            | Primary path                          |
|-----------------|---------------------------------------|
| Features        | `src/d2/features/`                    |
| ML              | `src/d2/models/`                      |
| Kafka worker    | `src/d2/streaming/`                   |
| API             | `src/d2/api/`                         |
| DB              | `src/d2/db/`                          |
| Metrics / CI    | `src/d2/observability/`, `.github/`   |

Cross-cutting changes (e.g. `docs/INTEGRATION_D3.md`) need **reviewer awareness** — see [MEMBER_ROLES.md](MEMBER_ROLES.md) for who usually edits each area.

## Before opening a PR

1. `pytest` passes locally.
2. New public JSON fields are reflected in `docs/INTEGRATION_D3.md`.
3. No secrets committed — use `.env` locally (see `.env.example`).

## Commit messages

Use clear, imperative summaries: `Add vitals ingest schema`, `Fix rolling window edge case`.
