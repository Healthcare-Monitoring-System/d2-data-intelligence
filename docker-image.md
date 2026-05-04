# Docker Setup for D2 Data & Intelligence

This document explains the Docker configuration, services architecture, and workflows for deploying the D2 Data & Intelligence application.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Files Created](#files-created)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Connect to PostgreSQL and InfluxDB](#connect-to-postgresql-and-influxdb)
- [Services](#services)
- [Workflows](#workflows)
- [Configuration](#configuration)
- [Development vs Production](#development-vs-production)
- [Common Commands](#common-commands)
- [Troubleshooting](#troubleshooting)
- [Next Steps](#next-steps)

---

## Overview

The Docker setup enables D2 to run in containerized environments across development, testing, and production. It includes:

- **Multi-stage Dockerfile** for optimized image builds (~400MB vs ~1.2GB with single-stage)
- **Docker Compose** orchestration for local/CI environments with PostgreSQL, Kafka, and application services
- **Separate containers** for API and streaming worker, allowing independent scaling
- **Environment-driven configuration** for seamless transitions between environments

The setup follows Docker best practices:
- Non-root user execution (security)
- Health checks for service dependencies
- Minimal base images (Python 3.11-slim)
- Volume mounts for development hot-reload
- Network isolation via Docker networks

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Docker Compose Stack                     │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  ┌──────────────────┐         ┌──────────────────┐           │
│  │   D2 API        │         │  D2 Worker       │           │
│  │ (FastAPI)       │         │ (Kafka Consumer) │           │
│  │                  │         │                  │           │
│  │ Port: 8000      │         │ (No exposed port)│           │
│  └────────┬─────────┘         └────────┬─────────┘           │
│           │                           │                      │
│           └──────────────┬────────────┘                      │
│                          │                                   │
│           ┌──────────────▼────────────┐                      │
│           │   PostgreSQL (Database)  │                      │
│           │   Port: 5432             │                      │
│           │   Volume: postgres_data  │                      │
│           └──────────────────────────┘                       │
│                                                               │
│  ┌────────────────────────────────────────────────────────┐ │
│  │  Kafka + Zookeeper (Local Development)                │ │
│  │  Ports: 9092 (internal), 29092 (host)                 │ │
│  └────────────────────────────────────────────────────────┘ │
│                                                               │
│  Network: d2-network (bridge)                               │
│  Restart Policy: unless-stopped                             │
└─────────────────────────────────────────────────────────────┘
```

### Data Flow

```
External Clients  →  D2 API (Port 8000)  →  PostgreSQL
         ↓
    HTTP/REST                         
         
D1 Devices / External Kafka  →  D2 Worker  →  PostgreSQL
              ↓                                    ↓
         Kafka Topics                      Persistence &
    (vitals.raw, etc.)                    Feature Store
```

---

## Files Created

### 1. **Dockerfile** - Multi-stage container image

**Purpose:** Builds an optimized Docker image with the D2 application.

**Key Features:**
- **Builder stage:** Installs Python dependencies into a reusable virtualenv
- **CPU PyTorch wheel:** Avoids downloading the CUDA runtime stack during Docker/CI builds
- **Runtime stage:** Minimal image with only runtime dependencies
- **Non-root user:** Runs as `appuser` (UID 1000) for security
- **Health check:** Verifies API is responding on port 8000
- **Default CMD:** `uvicorn d2.api.app:app` (can be overridden for worker)

**Build size:** ~500MB (optimized with slim base image)

### 2. **docker-compose.yml** - Service orchestration

**Purpose:** Defines and connects all services (API, worker, database, Kafka).

**Services:**
1. **postgres** - PostgreSQL 16 database
2. **influxdb** - InfluxDB 2.x (time-series vitals, local dev)
3. **migrate** - One-shot SQL migration runner
4. **api** - FastAPI application server
5. **worker** - Kafka consumer/streaming processor
6. **kafka** - Kafka broker (for local development)
7. **zookeeper** - Zookeeper (required by Kafka)

**Features:**
- Health checks on critical services
- Volume mounts for data persistence and development
- Environment variable injection
- Network isolation (`d2-network`)
- Restart policies for reliability

### 3. **.dockerignore** - Build context optimization

**Purpose:** Excludes unnecessary files from Docker build context, reducing build time and image size.

**Excludes:**
- Git history and CI/CD workflows
- Python cache, virtual environments
- Data files, notebooks, documentation
- IDE configuration files
- Kafka certificates (mounted separately in production)

### 4. **.env.docker** - Environment defaults

**Purpose:** Provides sensible defaults for Docker Compose variables. Can be used with:
- `docker compose --env-file .env.docker ...`
- `.env` file in the repo root (not committed)
- Shell environment variables

---

## Prerequisites

### Required
- **Docker** (≥20.10) - [Install Docker](https://docs.docker.com/get-docker/)
- **Docker Compose** (≥1.29) - Usually included with Docker Desktop

### Verify Installation
```bash
docker --version
docker compose version
```

### System Requirements
- **Disk Space:** ~3GB (postgres volume + images)
- **Memory:** ≥2GB available (recommended 4GB+)
- **CPU:** ≥2 cores recommended

---

## Quick Start

### 1. Clone/Navigate to Repository
```bash
cd /home/nadeesha/d2-data-intelligence
```

### 2. Optional Environment File
```bash
# Defaults in docker-compose.yml are enough for local development.
# To make the defaults explicit, use:
docker compose --env-file .env.docker config

# For private local overrides, create .env (gitignored by default):
cp .env.docker .env
```

### 3. Build Images
```bash
# Build API and worker images
docker compose build

# Build specific service
docker compose build api
```

### 4. Start Services
```bash
# Start all services in background (rebuild images when code or Dockerfile changed)
docker compose up -d --build

# Same without rebuild
docker compose up -d

# Start with logs visible
docker compose up

# Start specific services only
docker compose up -d postgres api
```

### 5. Verify Services
```bash
# Check running containers
docker compose ps

# Expected output:
# NAME           STATUS           PORTS
# d2-postgres    Up (healthy)     5432/tcp
# d2-kafka       Up (healthy)     9092/tcp, 0.0.0.0:29092->29092/tcp
# d2-api         Up (running)     0.0.0.0:8000->8000/tcp
# d2-worker      Up (running)     (health check)
# d2-zookeeper   Up (running)     2181/tcp
```

### 6. Test API
```bash
# Check API health
curl http://localhost:8000/health

# Check API readiness, including the database connection
curl http://localhost:8000/ready

# View OpenAPI docs
open http://localhost:8000/docs   # macOS
xdg-open http://localhost:8000/docs  # Linux
start http://localhost:8000/docs  # Windows
```

### 7. Connect to PostgreSQL and InfluxDB

After `docker compose up -d --build`, wait until Postgres and InfluxDB are healthy (`docker compose ps`) and the one-shot `migrate` container has finished successfully. Then connect from your machine using the **published ports** (defaults below match `docker-compose.yml`; override with `POSTGRES_PORT`, `INFLUX_PORT`, `DB_*`, and `INFLUX_*` in `.env`).

#### PostgreSQL (from your laptop)

Compose maps the database to the host as **`localhost:<POSTGRES_PORT>`** (default **`5431`**) so it does not clash with a local Postgres on 5432.

| Setting | Default (if unset) |
| -------- | ------------------ |
| Host | `127.0.0.1` or `localhost` |
| Port | `5431` (`POSTGRES_PORT`) |
| User | `d2` (`DB_USER`) |
| Password | `d2_dev_password` (`DB_PASSWORD`) |
| Database | `d2_vitals` (`DB_NAME`) |

**psql (if installed on the host):**
```bash
psql "postgresql://d2:d2_dev_password@127.0.0.1:5431/d2_vitals"
```

**From inside the Postgres container (always port 5432 inside the network):**
```bash
docker compose exec postgres psql -U d2 -d d2_vitals
```

**DBeaver / pgAdmin:** create a PostgreSQL connection with the host, port, user, password, and database above. SSL is off for this local stack (`PG_SSL_REQUIRED=false` in app env).

**Connection string for app code on the host** (async SQLAlchemy): use the same host and port, for example `postgresql+asyncpg://d2:d2_dev_password@127.0.0.1:5431/d2_vitals`.

#### InfluxDB 2.x (from your laptop)

The Influx UI and HTTP API are on **`http://localhost:<INFLUX_PORT>`** (default **`8086`**).

| Setting | Default (if unset) |
| -------- | ------------------ |
| URL in browser | `http://localhost:8086` |
| Initial admin user | `admin` (`INFLUX_ADMIN_USER`) |
| Initial admin password | `dev_influx_admin_change_me` (`INFLUX_ADMIN_PASSWORD`) |
| Org | `d2` (`INFLUX_ORG`) |
| Bucket (vitals data) | `vitals` (`INFLUX_BUCKET`) |
| API token (writes / queries) | `dev-influx-token-change-me` (`INFLUX_ADMIN_TOKEN`) — must match what the worker/API use in `.env` |

1. Open **`http://localhost:8086`** and sign in with the admin user and password.  
2. Use **Data Explorer**: bucket **`vitals`**, measurement **`vitals`** (what the worker writes), pick a time range (e.g. past 1 hour), then **Submit**.  
3. Optional Flux query via Docker (replace the token if you overrode `INFLUX_ADMIN_TOKEN`):

```bash
docker exec -it d2-influxdb influx query \
  'from(bucket:"vitals") |> range(start: -1h) |> limit(n: 10)' \
  --host http://127.0.0.1:8086 \
  --org d2 \
  --token dev-influx-token-change-me
```

**Note:** If you change `INFLUX_ADMIN_TOKEN` in `.env` after InfluxDB has already been initialized, the data volume still holds the old token until you remove the volume (`docker compose down -v`) or reset Influx manually.

### 8. Stop Services
```bash
# Stop and remove containers (volumes persist)
docker compose down

# Stop and remove containers AND volumes
docker compose down -v
```

---

## Services

### PostgreSQL
- **Image:** `postgres:16-alpine`
- **Port:** `5432` inside the Docker network; on the host, **`${POSTGRES_PORT:-5431}:5432`** (default **5431**)
- **Volume:** `postgres_data` (named volume)
- **Credentials:** User `d2`, Password from `DB_PASSWORD` env var
- **Database:** `d2_vitals`
- **Health Check:** pg_isready every 10s

**Access from host:**
```bash
psql -h localhost -p 5431 -U d2 -d d2_vitals
# Password: d2_dev_password (or $DB_PASSWORD)
```

### InfluxDB 2.x
- **Image:** `influxdb:2.7-alpine`
- **Port:** **`${INFLUX_PORT:-8086}:8086`** on the host (default **8086**)
- **Volume:** `influxdb_data`
- **Purpose:** Time-series store for high-frequency vitals in local dev (worker writes when `INFLUX_URL` / token are set in compose env)
- **Health Check:** `influx ping`

**Access from host:** open `http://localhost:8086` and sign in with `INFLUX_ADMIN_USER` / `INFLUX_ADMIN_PASSWORD` from `.env` (see [Connect to PostgreSQL and InfluxDB](#connect-to-postgresql-and-influxdb)).

### D2 API
- **Image:** Built from `./Dockerfile`
- **Port:** 8000 (exposed to host)
- **Depends On:** postgres (healthy)
- **Command:** `uvicorn d2.api.app:app --host 0.0.0.0 --port 8000`
- **Endpoints:**
  - `GET /health` - Basic health check
  - `GET /ready` - Database connectivity check
  - `GET /docs` - OpenAPI documentation
  - API endpoints as per `src/d2/api/routes/`

**Endpoints from host:**
```bash
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

### D2 Worker
- **Image:** Built from `./Dockerfile`
- **Command:** `python -m d2.streaming.worker`
- **Depends On:** postgres (healthy), kafka (healthy)
- **Purpose:** Consumes raw vitals from Kafka, scores them, persists to DB
- **Logs:** `docker compose logs worker`

### Kafka (Local Development)
- **Image:** `confluentinc/cp-kafka:7.5.0`
- **Port:** 9092 (internal), 29092 (host for external access)
- **Topics:** Auto-created
- **Auto Topics:** Enabled by default (fine for dev, disable in production)

**Access from host:**
```bash
# Using kafka-topics CLI (if installed)
kafka-topics --bootstrap-server localhost:29092 --list

# Or from container
docker compose exec kafka kafka-topics --bootstrap-server kafka:9092 --list
```

### Zookeeper
- **Image:** `confluentinc/cp-zookeeper:7.5.0`
- **Port:** 2181 (internal only)
- **Purpose:** Coordinates Kafka broker (required)

---

## Workflows

### Workflow 1: Local Development with Hot Reload

**Scenario:** Developing API endpoints, testing features locally.

```bash
# 1. Start stack with API in foreground (see logs in real time)
docker compose up api postgres

# 2. In another terminal, watch logs
docker compose logs -f api

# 3. Edit Python files in src/d2/api/routes/
# Compose runs uvicorn with --reload, so API changes restart automatically.

# 4. Stop with Ctrl+C, restart with docker compose up api
```

**Why it works:** Volume mounts (`./src:/app/src:ro`) allow local code changes to be seen by the container. Running with `--reload` flag in uvicorn detects changes and restarts.

---

### Workflow 2: Full Stack Testing

**Scenario:** Testing API, worker, and database together.

```bash
# 1. Start all services
docker compose up -d

# 2. Apply/re-apply database migrations if needed
docker compose run --rm migrate

# 3. Run test suite
docker compose exec api pytest

# 4. Monitor worker processing
docker compose logs -f worker

# 5. Query database
docker compose exec postgres psql -U d2 -d d2_vitals -c "SELECT * FROM patients LIMIT 5;"

# 6. Clean up
docker compose down -v
```

---

### Workflow 3: Debugging Issues

**Scenario:** Container exits unexpectedly, services fail to connect.

```bash
# Check service status and error logs
docker compose ps          # Shows status of each container
docker compose logs api    # Last 100 lines of API logs
docker compose logs -f api # Tail logs in real-time

# Inspect a running container
docker compose exec api bash
  # Inside container:
  env | grep DATABASE_URL  # Verify env vars
  ping postgres            # Test network connectivity
  python -c "from d2 import config; print(config.get_settings())"

# Check service dependencies
docker compose logs postgres
docker compose logs kafka
```

---

### Workflow 4: Production Deployment

**Scenario:** Deploying to Kubernetes, Docker Swarm, or VPS.

**Before deploying:**

1. **Use external secrets** (not .env files):
   - Docker secrets in Swarm
   - Kubernetes secrets
   - HashiCorp Vault
   - AWS Secrets Manager

2. **Use external services** instead of composing:
   - Amazon RDS or Azure Database for PostgreSQL (not local postgres container)
   - Aiven, Confluent Cloud, or AWS MSK for Kafka (not local container)
   - Managed services provide HA, backups, monitoring

3. **Update docker compose for production:**
   ```yaml
   # Remove postgres and kafka services
   # Update environment variables to point to external services
   
   api:
     environment:
       DATABASE_URL: postgresql+asyncpg://user:pass@prod-db-host.rds.amazonaws.com/d2_vitals
       KAFKA_BOOTSTRAP_SERVERS: kafka-broker-1.msk.amazonaws.com:9092,kafka-broker-2.msk.amazonaws.com:9092
       KAFKA_SECURITY_PROTOCOL: SSL
       KAFKA_SSL_CAFILE: /run/secrets/kafka_ca
   ```

4. **Example: Deploy to Kubernetes:**
   ```bash
   # Generate Kubernetes manifests from compose
   kompose convert -f docker-compose.yml -o k8s/

   # OR use Helm charts for production orchestration
   # See: infra/helm/ (create if not present)
   ```

---

### Workflow 5: CI/CD Integration (GitHub Actions)

**Scenario:** Automatically build and test on every commit.

The repo includes `.github/workflows/ci.yml`, which now runs Python tests, applies database migrations, validates `docker compose config`, builds the app image, and smoke-tests `/ready` through the compose stack.

For registry publishing, add a separate deploy job on `main` after the Docker smoke test passes.

---

## Configuration

### Environment Variables

All configuration is environment-driven. Key variables:

#### Database
- `DATABASE_URL` - PostgreSQL connection string (asyncpg driver)
- `PG_SSL_REQUIRED` - Boolean; enable TLS for remote databases
- `DB_USER`, `DB_PASSWORD`, `DB_NAME` - Used by docker compose only

#### API
- `API_HOST` - Bind address (0.0.0.0 for all interfaces)
- `API_PORT` - Listen port (default 8000)
- `LOG_LEVEL` - Python logging level (INFO, DEBUG, etc.)

#### Kafka
- `KAFKA_BOOTSTRAP_SERVERS` - Broker addresses (comma-separated)
- `KAFKA_TOPIC_VITALS_RAW` - Inbound vitals topic
- `KAFKA_TOPIC_VITALS_SCORED` - Scored vitals output topic
- `KAFKA_TOPIC_ALERTS` - Alerts output topic
- `KAFKA_CONSUMER_GROUP` - Consumer group ID for worker
- `KAFKA_SECURITY_PROTOCOL` - PLAINTEXT or SSL

#### ML
- `MODEL_CHECKPOINT_PATH` - Path to trained model weights
- `MODEL_VERSION` - Semantic version of model

### Override Methods

**Priority order (highest to lowest):**
1. Shell environment: `export DATABASE_URL=...`
2. Compose env file: `docker compose --env-file .env.docker up`
3. `.env` file in repo root
4. Defaults in code / `.env.docker`

**Example:**
```bash
# Override for single run
LOG_LEVEL=DEBUG API_PORT=9000 docker compose up

# Or create .env and let Docker Compose read it automatically
cat > .env <<EOF
LOG_LEVEL=DEBUG
DB_PASSWORD=secure_password_here
KAFKA_BOOTSTRAP_SERVERS=prod-kafka.example.com:9092
EOF

docker compose up
```

---

## Development vs Production

### Development (Docker Compose)

**✅ Suitable for:**
- Local development and testing
- CI/CD test environments
- Proof-of-concept demonstrations

**⚠️ Limitations:**
- All services in single machine
- No built-in high availability
- Shared storage (postgres_data volume)
- No load balancing between containers

**Configuration:**
```yaml
# docker-compose.yml (as provided)
postgres:       # Local single-instance
kafka:          # Local single-instance
api:            # Single container
worker:         # Single container
```

### Production

**✅ Required components:**
- **Orchestration:** Kubernetes, Docker Swarm, or managed container platform
- **Database:** Managed PostgreSQL (RDS, Azure Database, Aiven, etc.)
- **Streaming:** Managed Kafka (Confluent Cloud, Aiven, AWS MSK, etc.)
- **Secrets:** HashiCorp Vault, AWS Secrets Manager, Kubernetes Secrets
- **Monitoring:** Prometheus, Grafana, ELK stack, Datadog, etc.
- **Logging:** Centralized logging (Splunk, DataDog, CloudWatch, etc.)
- **CI/CD:** GitHub Actions, GitLab CI, Jenkins, ArgoCD

**Example Production docker compose (external services only):**
```yaml
version: '3.9'

services:
  api:
    image: myrepo/d2:1.0.0
    replicas: 3
    environment:
      DATABASE_URL: postgresql+asyncpg://user:${DB_PASS}@prod-db.rds.amazonaws.com/d2_vitals
      KAFKA_BOOTSTRAP_SERVERS: kafka-1.msk.amazonaws.com:9092,kafka-2.msk.amazonaws.com:9092
      KAFKA_SECURITY_PROTOCOL: SSL
      KAFKA_SSL_CAFILE: /run/secrets/kafka_ca
  
  worker:
    image: myrepo/d2:1.0.0
    command: python -m d2.streaming.worker
    replicas: 2
    environment:
      DATABASE_URL: postgresql+asyncpg://user:${DB_PASS}@prod-db.rds.amazonaws.com/d2_vitals
      KAFKA_BOOTSTRAP_SERVERS: kafka-1.msk.amazonaws.com:9092,kafka-2.msk.amazonaws.com:9092
      KAFKA_SECURITY_PROTOCOL: SSL

# No postgres, kafka, or zookeeper services
```

**Production Checklist:**
- [ ] Secrets not in .env files (use Vault/Secrets Manager)
- [ ] Database backups configured
- [ ] Kafka replication factor ≥3
- [ ] API replicas ≥2 (load balancing)
- [ ] Worker replicas ≥2 (consumer group scaling)
- [ ] Health checks defined and monitored
- [ ] Logs centralized and searchable
- [ ] Metrics collected for alerting
- [ ] Disaster recovery plan (RTO/RPO defined)

---

## Common Commands

### Build and Startup
```bash
# Build all images
docker compose build

# Build specific service
docker compose build api

# Start all services
docker compose up -d

# Start with logs visible
docker compose up

# Start specific services
docker compose up -d postgres kafka
```

### Service Management
```bash
# View running containers
docker compose ps

# Check service logs
docker compose logs api
docker compose logs -f api          # Tail (-f = follow)
docker compose logs --tail=50 api   # Last 50 lines

# Execute command in running container
docker compose exec api bash
docker compose exec api pytest tests/

# Stop services
docker compose stop

# Restart services
docker compose restart api

# Remove containers (keep volumes)
docker compose down

# Remove containers and volumes
docker compose down -v
```

### Database Interactions
```bash
# Connect to PostgreSQL
docker compose exec postgres psql -U d2 -d d2_vitals

# Run migrations
docker compose exec api python -m d2.db.migrations.run

# Backup database
docker compose exec postgres pg_dump -U d2 d2_vitals > backup.sql

# Restore database
docker compose exec -T postgres psql -U d2 d2_vitals < backup.sql
```

### Debugging
```bash
# View container resource usage
docker stats

# Inspect image layers
docker image history d2-data-intelligence:latest

# Inspect running container
docker inspect d2-api

# View network details
docker network ls
docker network inspect d2-data-intelligence_d2-network
```

### Cleanup
```bash
# Remove unused images
docker image prune

# Remove unused volumes
docker volume prune

# Remove unused networks
docker network prune

# Full cleanup (warning: removes all unused Docker resources)
docker system prune -a
```

---

## Troubleshooting

### Issue: "Cannot connect to the database"

**Symptoms:**
- `docker compose logs api` shows `OperationalError: (asyncpg.exceptions.IntegrityConstraintViolationError)`
- `GET /ready` returns 503

**Causes:**
1. PostgreSQL container not healthy
2. Incorrect DATABASE_URL
3. Network connectivity issue

**Solutions:**
```bash
# Check PostgreSQL health
docker compose ps postgres          # Status column should be "Up (healthy)"
docker compose logs postgres        # Check for startup errors

# Verify DATABASE_URL
docker compose exec api echo $DATABASE_URL

# Test connectivity from API container
docker compose exec api bash
ping postgres
psql -h postgres -U d2 -d d2_vitals -c "SELECT 1"  # Inside container

# Restart PostgreSQL
docker compose restart postgres
docker compose up api               # Retry after restart
```

---

### Issue: "Worker keeps restarting"

**Symptoms:**
- `docker compose ps` shows worker status as "Restarting"
- `docker compose logs worker` shows errors

**Causes:**
1. Kafka broker not available
2. Invalid Kafka configuration
3. Code error in worker.py

**Solutions:**
```bash
# Check Kafka status
docker compose ps kafka             # Should be "Up (healthy)"
docker compose logs kafka

# Check worker logs
docker compose logs -f worker

# Test Kafka connectivity from worker
docker compose exec worker bash
python -c "from d2.streaming.kafka_io import create_consumer; create_consumer()"

# Temporarily disable worker to debug API
docker compose up -d api postgres  # Without worker
```

---

### Issue: "Port already in use"

**Symptoms:**
- `docker compose up` fails: `Address already in use` or `Ports are not available`

**Causes:**
- Another service/container using port 5432, 8000, or 29092

**Solutions:**
```bash
# Check what's using the port
lsof -i :8000                       # macOS/Linux
netstat -ano | findstr :8000        # Windows

# Kill the process
kill -9 <PID>                       # macOS/Linux
taskkill /PID <PID> /F              # Windows

# Or use different ports for this run
API_PORT=9000 POSTGRES_PORT=5433 docker compose up
```

---

### Issue: "Volume permission denied"

**Symptoms:**
- `docker compose exec api` commands fail with permission errors
- Logs show "PermissionError"

**Causes:**
- Volume mounted with wrong ownership
- SELinux or AppArmor restrictions

**Solutions:**
```bash
# Check volume ownership
docker volume inspect postgres_data

# Run with explicit user/group
docker compose exec --user root api bash
chown -R appuser:appuser /app

# Or rebuild image and restart
docker compose down -v
docker compose up -d --build
```

---

### Issue: "Image build fails"

**Symptoms:**
- `docker compose build` fails with compilation errors

**Causes:**
- Missing system dependencies (gcc, etc.)
- Invalid Python version
- Corrupted cache

**Solutions:**
```bash
# Clear build cache and retry
docker compose build --no-cache api

# Check Dockerfile syntax
docker build --no-cache -f Dockerfile .

# Run build in verbose mode
docker compose build --verbose api
```

---

## Next Steps

### 1. **Prepare for Production**
   - [ ] Set up external PostgreSQL database
   - [ ] Configure managed Kafka (Aiven, Confluent Cloud, AWS MSK)
   - [ ] Implement secrets management (Vault, AWS Secrets Manager)
   - [ ] Add centralized logging (ELK, Splunk, DataDog)
   - [ ] Set up monitoring and alerting (Prometheus, Grafana)

### 2. **Enhance Current Setup**
   - [ ] Add container registry credentials for private image repos
   - [ ] Implement multi-stage deployments (dev → staging → prod)
   - [ ] Create Kubernetes manifests (`kompose convert` or Helm charts)
   - [ ] Add backup and disaster recovery procedures

### 3. **Optimize Performance**
   - [ ] Profile API endpoints for bottlenecks
   - [ ] Tune Kafka consumer batch size / concurrency
   - [ ] Implement caching layer (Redis)
   - [ ] Add load balancing (nginx, HAProxy)

### 4. **Security Hardening**
   - [ ] Enable TLS/SSL for Kafka and PostgreSQL
   - [ ] Implement API authentication (OAuth2 via Keycloak)
   - [ ] Rotate secrets regularly
   - [ ] Run security scanning on images (Trivy, Snyk)
   - [ ] Implement network policies (Kubernetes NetworkPolicy)

### 5. **Monitoring & Observability**
   - [ ] Add Prometheus metrics endpoint (`/metrics`)
   - [ ] Configure distributed tracing (OpenTelemetry, Jaeger)
   - [ ] Set up alerting rules for critical metrics
   - [ ] Create runbooks for common incidents

---

## References

- [Docker Documentation](https://docs.docker.com/)
- [Docker Compose Reference](https://docs.docker.com/compose/compose-file/)
- [FastAPI Deployment](https://fastapi.tiangolo.com/deployment/)
- [Kafka Documentation](https://kafka.apache.org/documentation/)
- [PostgreSQL Docker Image](https://hub.docker.com/_/postgres)
- [Kubernetes Deployment](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/)

---

## Support & Questions

For issues or questions:
1. Check [Troubleshooting](#troubleshooting) section
2. Review container logs: `docker compose logs <service>`
3. Consult [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for D2 architecture
4. See [Kafka stream and database/HOW_TO_RUN.md](Kafka%20stream%20and%20database/HOW_TO_RUN.md) for streaming details

---

**Last Updated:** May 4, 2026  
**Docker Version Tested:** 20.10+  
**Docker Compose Version Tested:** 1.29+  
**Python Version:** 3.11  
**PostgreSQL Version:** 16  
**Kafka Version:** 7.5.0
