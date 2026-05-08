# Docker

The repo root **`docker-compose.yml`** runs local **PostgreSQL**, **InfluxDB 2.x**, **Kafka** + **Zookeeper**, one-shot **migrate**, **api**, and **worker** against the same **`Dockerfile`**.

## Quick start (full stack)

From the repo root (`medical_d2/`):

```powershell
cd d:\medical_d2
copy .env.example .env
# Optional: set INFLUX_ADMIN_TOKEN / INFLUX_ADMIN_PASSWORD in .env (must match what compose uses for init)
docker compose up -d
```

- **API:** http://127.0.0.1:18000/docs  
- **Postgres:** `localhost:5432` (defaults `d2` / `d2_dev_password` / `d2_vitals` unless `DB_*` in `.env`)  
- **InfluxDB UI:** http://127.0.0.1:8086 — login with `INFLUX_ADMIN_USER` / `INFLUX_ADMIN_PASSWORD` from `.env` (defaults in `docker-compose.yml`).  
- **Prometheus:** http://127.0.0.1:19091  
- **Grafana:** http://127.0.0.1:13000 — login with `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` from `.env` (defaults in `docker-compose.yml`).  
- **Kafka external bootstrap:** `localhost:29093` (set `KAFKA_PORT` in `.env` if you need a different host port).  
- **Influx token for apps:** `INFLUX_ADMIN_TOKEN` (same value is passed to `api`/`worker` as `INFLUX_TOKEN`).

Grafana opens with the Prometheus datasource already configured. If you want to verify login after the first boot, open Grafana in a browser and sign in with the credentials above; the system and healthcare dashboards should appear in the D2 folder.

## Importing dashboards (manual)

If dashboards do not appear automatically, import them manually:

- **Via Grafana UI:** Sign in to Grafana → "Create" (plus) → "Import" → upload `infra/grafana/dashboards/system-monitoring.json` or `infra/grafana/dashboards/healthcare-monitoring.json`.
- **Via provisioning (recommended):** The compose mounts `infra/grafana/provisioning` into the container and the `dashboards` folder into `/var/lib/grafana/dashboards`. Provisioning is automatic on Grafana startup.

To restart Grafana and re-apply provisioning after changes:

```powershell
docker compose restart grafana
```

Verify Grafana health and datasource programmatically:

```powershell
# wait a few seconds after restart, then
Invoke-WebRequest http://127.0.0.1:13000/api/health -UseBasicParsing
Invoke-WebRequest http://127.0.0.1:13000/api/datasources -UseBasicParsing -Headers @{Authorization = "Basic $([Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes('admin:dev-grafana-change-me')))"}
```

If you set `GRAFANA_PORT` in `.env`, replace `13000` above with that value.

**Note:** After the first `influxdb` container init, changing `DOCKER_INFLUXDB_INIT_*` does nothing until you remove the **`influxdb_data`** volume (`docker compose down -v` — destructive for local Influx data).

### Aiven Kafka + SSL from the `worker` container

The worker reads **`KAFKA_SSL_*`** paths relative to the repo root (inside Docker that is **`/app`**). Put Aiven’s **`ca.pem`**, **`service.cert`**, and **`service.key`** under **`infra/certs/`** on the host. Compose mounts **`./infra/certs` → `/app/infra/certs`** on the worker so **`infra/certs/ca.pem`** resolves correctly. Without those files, TLS fails with *certificate verify failed / self-signed certificate*.

### If `d2-kafka` fails or stays unhealthy

1. **Docker Desktop → Settings → Resources:** give at least **~6 GB RAM** (Kafka + ZK + Postgres + Influx are heavy).
2. **Logs:** `docker compose logs kafka` and `docker compose logs zookeeper`.
3. **Clean restart:** `docker compose down` then `docker compose up -d` (compose waits for **ZooKeeper healthy** before starting Kafka; Kafka healthcheck allows up to ~90s to become ready on slow laptops).

If you only need the API and databases, start **without** Kafka/worker (see below).

## Postgres + Influx only (no Kafka/worker)

```powershell
docker compose up -d postgres influxdb
docker compose run --rm migrate
```

## API on host, databases in Docker

Point `.env` at `localhost`:

- `DATABASE_URL=postgresql+asyncpg://d2:d2_dev_password@localhost:5432/d2_vitals`  
- `INFLUX_URL=http://127.0.0.1:8086`  
- `INFLUX_TOKEN=<same as INFLUX_ADMIN_TOKEN in compose/.env>`

---

**Legacy note:** you can still run the API without Docker:

```powershell
cd path\to\medical_d2
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:PYTHONPATH = "src"
uvicorn d2.api.app:app --reload --port 8000
```
