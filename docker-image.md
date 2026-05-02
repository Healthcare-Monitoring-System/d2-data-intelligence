# Docker Setup for D2 Data & Intelligence

This document explains the Docker configuration, services architecture, and workflows for deploying the D2 Data & Intelligence application.

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Files Created](#files-created)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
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
- **Builder stage:** Compiles Python packages with build dependencies (gcc, g++)
- **Runtime stage:** Minimal image with only runtime dependencies
- **Non-root user:** Runs as `appuser` (UID 1000) for security
- **Health check:** Verifies API is responding on port 8000
- **Default CMD:** `uvicorn d2.api.app:app` (can be overridden for worker)

**Build size:** ~500MB (optimized with slim base image)

### 2. **docker-compose.yml** - Service orchestration

**Purpose:** Defines and connects all services (API, worker, database, Kafka).

**Services:**
1. **postgres** - PostgreSQL 16 database
2. **api** - FastAPI application server
3. **worker** - Kafka consumer/streaming processor
4. **kafka** - Kafka broker (for local development)
5. **zookeeper** - Zookeeper (required by Kafka)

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

**Purpose:** Provides sensible defaults for docker-compose variables. Can be overridden via:
- `-e` flags: `docker-compose -e DB_PASSWORD=new_pass`
- `.env.local` file (not committed)
- Shell environment variables

---

## Prerequisites

### Required
- **Docker** (≥20.10) - [Install Docker](https://docs.docker.com/get-docker/)
- **Docker Compose** (≥1.29) - Usually included with Docker Desktop

### Verify Installation
```bash
docker --version
docker-compose --version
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

### 2. Create Environment File
```bash
# Copy .env.docker to .env.local (optional overrides)
cp .env.docker .env.local

# Or use .env.docker as-is (default development settings)
```

### 3. Build Images
```bash
# Build API and worker images
docker-compose build

# Build specific service
docker-compose build api
```

### 4. Start Services
```bash
# Start all services in background
docker-compose up -d

# Start with logs visible
docker-compose up

# Start specific services only
docker-compose up -d postgres api
```

### 5. Verify Services
```bash
# Check running containers
docker-compose ps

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

# Expected response:
# {"status":"ok","database":"connected",...}

# View OpenAPI docs
open http://localhost:8000/docs   # macOS
xdg-open http://localhost:8000/docs  # Linux
start http://localhost:8000/docs  # Windows
```

### 7. Stop Services
```bash
# Stop and remove containers (volumes persist)
docker-compose down

# Stop and remove containers AND volumes
docker-compose down -v
```

---

## Services

### PostgreSQL
- **Image:** `postgres:16-alpine`
- **Port:** 5432 (internal), exposed to host
- **Volume:** `postgres_data` (named volume)
- **Credentials:** User `d2`, Password from `DB_PASSWORD` env var
- **Database:** `d2_vitals`
- **Health Check:** pg_isready every 10s

**Access from host:**
```bash
psql -h localhost -U d2 -d d2_vitals
# Password: d2_dev_password (or $DB_PASSWORD)
```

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
- **Logs:** `docker-compose logs worker`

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
docker-compose exec kafka kafka-topics --bootstrap-server kafka:9092 --list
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
# 1. Start stack with API in foreground (see logs in real-time)
docker-compose up api postgres

# 2. In another terminal, watch logs
docker-compose logs -f api

# 3. Edit Python files in src/d2/api/routes/
# Changes reflect immediately (volume mount: ./src:/app/src:ro)

# 4. Stop with Ctrl+C, restart with docker-compose up api
```

**Why it works:** Volume mounts (`./src:/app/src:ro`) allow local code changes to be seen by the container. Running with `--reload` flag in uvicorn detects changes and restarts.

---

### Workflow 2: Full Stack Testing

**Scenario:** Testing API, worker, and database together.

```bash
# 1. Start all services
docker-compose up -d

# 2. Seed database (if needed)
docker-compose exec api python -c "from d2.db import connection; connection.init_db()"

# 3. Run test suite
docker-compose exec api pytest tests/

# 4. Monitor worker processing
docker-compose logs -f worker

# 5. Query database
docker-compose exec postgres psql -U d2 -d d2_vitals -c "SELECT * FROM patients LIMIT 5;"

# 6. Clean up
docker-compose down -v
```

---

### Workflow 3: Debugging Issues

**Scenario:** Container exits unexpectedly, services fail to connect.

```bash
# Check service status and error logs
docker-compose ps          # Shows status of each container
docker-compose logs api    # Last 100 lines of API logs
docker-compose logs -f api # Tail logs in real-time

# Inspect a running container
docker-compose exec api bash
  # Inside container:
  env | grep DATABASE_URL  # Verify env vars
  ping postgres            # Test network connectivity
  python -c "from d2 import config; print(config.get_settings())"

# Check service dependencies
docker-compose logs postgres
docker-compose logs kafka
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

3. **Update docker-compose for production:**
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

**Create `.github/workflows/docker.yml`:**

```yaml
name: Docker Build & Test

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main, develop]

jobs:
  build-and-test:
    runs-on: ubuntu-latest
    
    services:
      postgres:
        image: postgres:16-alpine
        env:
          POSTGRES_PASSWORD: postgres
          POSTGRES_DB: d2_vitals_test
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
        ports:
          - 5432:5432
    
    steps:
      - uses: actions/checkout@v3
      
      - name: Build Docker image
        run: docker build -t d2:${{ github.sha }} .
      
      - name: Run tests in container
        run: |
          docker run --rm \
            --network host \
            -e DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/d2_vitals_test \
            d2:${{ github.sha }} \
            pytest tests/
      
      - name: Push to registry (main branch only)
        if: github.ref == 'refs/heads/main'
        run: |
          echo ${{ secrets.DOCKER_PASSWORD }} | docker login -u ${{ secrets.DOCKER_USERNAME }} --password-stdin
          docker tag d2:${{ github.sha }} myrepo/d2:latest
          docker push myrepo/d2:latest
```

---

## Configuration

### Environment Variables

All configuration is environment-driven. Key variables:

#### Database
- `DATABASE_URL` - PostgreSQL connection string (asyncpg driver)
- `PG_SSL_REQUIRED` - Boolean; enable TLS for remote databases
- `DB_USER`, `DB_PASSWORD`, `DB_NAME` - Used by docker-compose only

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
2. Docker-compose `-e`: `docker-compose -e DATABASE_URL=... up`
3. `.env` file in repo root
4. Defaults in code / `.env.docker`

**Example:**
```bash
# Override for single run
docker-compose -e LOG_LEVEL=DEBUG -e API_PORT=9000 up

# Or create .env.local and source it
cat > .env.local <<EOF
LOG_LEVEL=DEBUG
DB_PASSWORD=secure_password_here
KAFKA_BOOTSTRAP_SERVERS=prod-kafka.example.com:9092
EOF

docker-compose --env-file .env.local up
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

**Example Production docker-compose (external services only):**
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
docker-compose build

# Build specific service
docker-compose build api

# Start all services
docker-compose up -d

# Start with logs visible
docker-compose up

# Start specific services
docker-compose up -d postgres kafka
```

### Service Management
```bash
# View running containers
docker-compose ps

# Check service logs
docker-compose logs api
docker-compose logs -f api          # Tail (-f = follow)
docker-compose logs --tail=50 api   # Last 50 lines

# Execute command in running container
docker-compose exec api bash
docker-compose exec api pytest tests/

# Stop services
docker-compose stop

# Restart services
docker-compose restart api

# Remove containers (keep volumes)
docker-compose down

# Remove containers and volumes
docker-compose down -v
```

### Database Interactions
```bash
# Connect to PostgreSQL
docker-compose exec postgres psql -U d2 -d d2_vitals

# Run migrations
docker-compose exec api python -m d2.db.migrations.run

# Backup database
docker-compose exec postgres pg_dump -U d2 d2_vitals > backup.sql

# Restore database
docker-compose exec -T postgres psql -U d2 d2_vitals < backup.sql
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
- `docker-compose logs api` shows `OperationalError: (asyncpg.exceptions.IntegrityConstraintViolationError)`
- `GET /ready` returns 503

**Causes:**
1. PostgreSQL container not healthy
2. Incorrect DATABASE_URL
3. Network connectivity issue

**Solutions:**
```bash
# Check PostgreSQL health
docker-compose ps postgres          # Status column should be "Up (healthy)"
docker-compose logs postgres        # Check for startup errors

# Verify DATABASE_URL
docker-compose exec api echo $DATABASE_URL

# Test connectivity from API container
docker-compose exec api bash
ping postgres
psql -h postgres -U d2 -d d2_vitals -c "SELECT 1"  # Inside container

# Restart PostgreSQL
docker-compose restart postgres
docker-compose up api               # Retry after restart
```

---

### Issue: "Worker keeps restarting"

**Symptoms:**
- `docker-compose ps` shows worker status as "Restarting"
- `docker-compose logs worker` shows errors

**Causes:**
1. Kafka broker not available
2. Invalid Kafka configuration
3. Code error in worker.py

**Solutions:**
```bash
# Check Kafka status
docker-compose ps kafka             # Should be "Up (healthy)"
docker-compose logs kafka

# Check worker logs
docker-compose logs -f worker

# Test Kafka connectivity from worker
docker-compose exec worker bash
python -c "from d2.streaming.kafka_io import create_consumer; create_consumer()"

# Temporarily disable worker to debug API
docker-compose up -d api postgres  # Without worker
```

---

### Issue: "Port already in use"

**Symptoms:**
- `docker-compose up` fails: `Address already in use` or `Ports are not available`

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

# Or use different port in docker-compose
docker-compose -e API_PORT=9000 -e POSTGRES_PORT=5433 up
```

---

### Issue: "Volume permission denied"

**Symptoms:**
- `docker-compose exec api` commands fail with permission errors
- Logs show "PermissionError"

**Causes:**
- Volume mounted with wrong ownership
- SELinux or AppArmor restrictions

**Solutions:**
```bash
# Check volume ownership
docker volume inspect postgres_data

# Run with explicit user/group
docker-compose exec --user root api bash
chown -R appuser:appuser /app

# Or rebuild image and restart
docker-compose down -v
docker-compose up -d --build
```

---

### Issue: "Image build fails"

**Symptoms:**
- `docker-compose build` fails with compilation errors

**Causes:**
- Missing system dependencies (gcc, etc.)
- Invalid Python version
- Corrupted cache

**Solutions:**
```bash
# Clear build cache and retry
docker-compose build --no-cache api

# Check Dockerfile syntax
docker build --no-cache -f Dockerfile .

# Run build in verbose mode
docker-compose build --verbose api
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
2. Review container logs: `docker-compose logs <service>`
3. Consult [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for D2 architecture
4. See [Kafka stream and database/HOW_TO_RUN.md](Kafka%20stream%20and%20database/HOW_TO_RUN.md) for streaming details

---

**Last Updated:** May 2, 2026  
**Docker Version Tested:** 20.10+  
**Docker Compose Version Tested:** 1.29+  
**Python Version:** 3.11  
**PostgreSQL Version:** 16  
**Kafka Version:** 7.5.0
