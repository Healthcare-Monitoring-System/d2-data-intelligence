# Server Team Guide

This guide explains how to check the shared D2 Docker server, how the team should access it, and how to deploy code without running a local database on every laptop.

## Server Model

The server is the shared runtime for:

- FastAPI API
- PostgreSQL database
- InfluxDB
- Kafka and Zookeeper, if enabled
- D2 worker
- One-shot database migrations

Team members should still edit code on their own machines, push changes to Git, then deploy by pulling those changes on the server. Do not edit project files directly on the server unless it is an emergency fix.

## First Health Checks

SSH into the server:

```bash
ssh root@139.59.66.194  #SERVER_IP  
cd ~/d2-data-intelligence
```

Check Docker and Compose:

```bash
docker --version
docker compose version
systemctl status docker --no-pager
```

Check all containers:

```bash
docker compose ps
```

Healthy output should show important services like `api`, `postgres`, `influxdb`, `kafka`, and `worker` as `running` or `healthy`. The `migrate` service normally exits after completing successfully.

Check logs:

```bash
docker compose logs --tail=100 api
docker compose logs --tail=100 worker
docker compose logs --tail=100 postgres
```

Follow logs live:

```bash
docker compose logs -f api
```

## API Checks

From the server:

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/ready
```

Expected:

- `/health` returns status `ok`.
- `/ready` returns HTTP 200 when the API can reach Postgres.
- `/ready` returns HTTP 503 when the database URL, password, DNS, port, or database container is wrong.

From your own laptop:

```bash
curl http://SERVER_IP:8000/health
curl http://SERVER_IP:8000/ready
```

If this does not work, check the cloud firewall and server firewall. For a basic demo, allow TCP `8000` only from trusted team IP addresses.

## Database Checks

Check that Postgres is running:

```bash
docker compose ps postgres
docker compose logs --tail=100 postgres
```

Open a Postgres shell inside the container:

```bash
docker compose exec postgres psql -U d2 -d d2_vitals
```

Inside `psql`, useful checks:

```sql
\dt
SELECT 1;
SELECT COUNT(*) FROM patients;
SELECT COUNT(*) FROM devices;
SELECT COUNT(*) FROM alerts;
```

Exit:

```sql
\q
```

If table names differ, run `\dt` first and inspect the actual schema.

Run migrations manually if needed:

```bash
docker compose run --rm migrate
```

## Team Database Access Without Local Postgres

Recommended: do not expose Postgres directly to the public internet.

Use an SSH tunnel from your laptop:

```bash
ssh -L 5431:127.0.0.1:5431 root@SERVER_IP
```

Keep that terminal open. In another terminal or in your local `.env`, point your local API/scripts to:

```env
DATABASE_URL=postgresql+asyncpg://d2:DB_PASSWORD@127.0.0.1:5431/d2_vitals
PG_SSL_REQUIRED=false
```

This lets local code use the server database without running a local database.

Important rules:

- Never commit `.env`.
- Never paste database passwords in Git, tickets, screenshots, or chat.
- Do not run destructive SQL against the shared database unless the team agrees.
- For experiments, create test records with clear names or use a separate test database.

## Server Access For Team Members

Each team member should use SSH keys, not shared passwords.

On the team member laptop:

```bash
ssh-keygen -t ed25519 -C "name@team"
cat ~/.ssh/id_ed25519.pub
```

On the server, add the public key:

```bash
mkdir -p ~/.ssh
nano ~/.ssh/authorized_keys
chmod 700 ~/.ssh
chmod 600 ~/.ssh/authorized_keys
```

Then the team member connects with:

```bash
ssh root@SERVER_IP
```

For better security, create one Linux user per person later and grant only the access they need. Avoid sharing the root SSH private key.

## Code Workflow

The server should not be the source of truth for code. GitHub or your Git remote is the source of truth.

Normal developer flow:

```bash
git checkout main
git pull
git checkout -b feature/my-change
# edit code locally
pytest
git add .
git commit -m "Describe the change"
git push origin feature/my-change
```

Open a pull request. After review, merge into `main`.

Deploy on the server:

```bash
ssh root@SERVER_IP
cd ~/d2-data-intelligence
git status
git pull origin main
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/ready
```

If only environment variables changed:

```bash
docker compose up -d
```

If dependencies, Dockerfile, or source changed:

```bash
docker compose up -d --build
```

## Pulling Changes From The Server

The team should usually pull from Git, not from the server.

If someone made an emergency server edit, commit it on the server and push it back to Git:

```bash
cd ~/d2-data-intelligence
git status
git checkout -b hotfix/server-change
git add .
git commit -m "Hotfix from server"
git push origin hotfix/server-change
```

Then open a pull request from `hotfix/server-change`.

Do not leave uncommitted server edits. They make future deploys confusing and risky.

## Common Commands

Restart everything:

```bash
docker compose restart
```

Restart only API:

```bash
docker compose restart api
```

Rebuild and restart:

```bash
docker compose up -d --build
```

Stop stack:

```bash
docker compose down
```

View container resource usage:

```bash
docker stats
```

Check disk usage:

```bash
df -h
docker system df
```

## Backup Reminder

Before risky changes, back up Postgres:

```bash
docker compose exec postgres pg_dump -U d2 d2_vitals > d2_vitals_backup.sql
```

Restore only when the team agrees:

```bash
cat d2_vitals_backup.sql | docker compose exec -T postgres psql -U d2 -d d2_vitals
```

Do not run `docker compose down -v` on the server unless everyone agrees. It deletes Docker volumes, including database data.

## Production Notes

This Compose stack is acceptable for a shared development or demo server. For production, prefer:

- Managed Postgres instead of local container Postgres
- Managed Kafka instead of local Kafka/Zookeeper
- HTTPS in front of the API
- Restricted CORS
- Authentication and authorization
- Regular database backups
- Cloud firewall rules that expose only required ports
