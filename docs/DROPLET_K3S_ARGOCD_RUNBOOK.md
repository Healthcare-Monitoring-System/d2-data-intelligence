# Droplet k3s and Argo CD Runbook

This is the step-by-step guide for running D2 on your Droplet with Kubernetes and Argo CD.

Use this when you want to move away from:

```bash
docker compose up -d --build
```

and toward:

```text
GitHub -> Argo CD -> Kubernetes -> running app
```

## Should This Be Done On The Droplet?

Yes, for your current budget and learning stage.

Use the Droplet as a single-node Kubernetes server with `k3s`. This gives you real Kubernetes and Argo CD without needing a paid managed Kubernetes cluster.

Recommended Droplet size:

- Minimum for learning: 2 GB RAM
- Better: 4 GB RAM
- Full stack with Kafka/Postgres/worker/API: 4 GB+ strongly recommended

If the Droplet has only 1 GB RAM, Kubernetes plus this app stack may struggle.

## Big Picture

You will do this:

1. Push your code to GitHub.
2. GitHub Actions builds a Docker image.
3. GitHub Actions pushes the Docker image to GitHub Container Registry.
4. Install k3s on the Droplet.
5. Install Argo CD on k3s.
6. Create the Kubernetes database secret on the Droplet.
7. Edit the Kubernetes manifests to use your real image.
8. Edit the Argo CD Application to use your real GitHub repo.
9. Commit and push the manifests.
10. Apply the Argo CD Application.
11. Argo CD deploys D2.

## Step 0: Stop Docker Compose

If Docker Compose is currently running the same app on the Droplet, stop it before moving to Kubernetes:

```bash
cd ~/d2-data-intelligence
docker compose down
```

Do not run this unless you intentionally want to delete database volumes:

```bash
docker compose down -v
```

## Step 1: Push Repo Changes To GitHub

From your local machine:

```bash
git status
git add README.md docs infra
git commit -m "Add Kubernetes and Argo CD deployment guides"
git push origin main
```

If your team uses pull requests, push to a branch instead:

```bash
git checkout -b infra/k8s-argocd
git add README.md docs infra
git commit -m "Add Kubernetes and Argo CD deployment guides"
git push origin infra/k8s-argocd
```

Then merge the PR.

## Step 2: Build And Push Docker Image To GHCR

The repo includes a GitHub Actions workflow at `.github/workflows/docker-image.yml`.

When code is pushed to `main`, GitHub Actions builds the Dockerfile and pushes:

```text
ghcr.io/healthcare-monitoring-system/d2-data-intelligence:latest
ghcr.io/healthcare-monitoring-system/d2-data-intelligence:sha-<commit-sha>
```

The Kubernetes manifests use `latest`, so for normal team development you do not need to change image tags every commit.

When you push a Git tag like `v0.1.0`, the workflow also pushes:

```text
ghcr.io/healthcare-monitoring-system/d2-data-intelligence:v0.1.0
```

Tagged images are optional. Use them later for formal releases.

You can also run it manually from GitHub:

```text
GitHub repo -> Actions -> Build and Push GHCR Image -> Run workflow
```

Use `image_tag` only if you want an extra optional tag like:

```text
0.1.0
```

For normal deployment, just commit and push to `main`:

```bash
git checkout main
git pull origin main
git push origin main
```

Then check:

```text
GitHub repo -> Actions
GitHub repo -> Packages
```

If the workflow fails with a package permission error, go to:

```text
GitHub repo -> Settings -> Actions -> General -> Workflow permissions
```

Enable:

```text
Read and write permissions
```

The workflow uses `GITHUB_TOKEN`, so you do not need to create a Docker Hub account or a Docker Hub token.

## Step 3: Check Kubernetes Image Names

In these files:

```text
infra/k8s/base/api-deployment.yaml
infra/k8s/base/worker-deployment.yaml
infra/k8s/base/migrate-job.yaml
```

Replace:

```text
ghcr.io/healthcare-monitoring-system/d2-data-intelligence:latest
```

Only replace it if you intentionally want a fixed release tag, for example:

```text
ghcr.io/healthcare-monitoring-system/d2-data-intelligence:v0.1.0
```

For the default setup, leave it as `latest`.

Commit and push only if you changed these files:

```bash
git add infra/k8s/base
git commit -m "Point Kubernetes manifests to D2 image"
git push origin main
```

## Step 4: Install k3s On The Droplet

SSH into the Droplet:

```bash
ssh root@SERVER_IP
```

Install k3s:

```bash
curl -sfL https://get.k3s.io | sh -
```

Check node:

```bash
kubectl get nodes
kubectl get pods -A
```

You should see one node with status `Ready`.

If `kubectl` says permission denied, use:

```bash
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
kubectl get nodes
```

## Step 5: Install Argo CD

On the Droplet:

```bash
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
```

Wait for Argo CD:

```bash
kubectl get pods -n argocd
```

Keep checking until the pods are `Running`.

## Step 6: Access Argo CD UI

On the Droplet, run:

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443 --address 0.0.0.0
```

Then open this in your browser:

```text
https://SERVER_IP:8080
```

Your browser will warn about HTTPS certificate trust. That is expected for this temporary access method.

Get the first password:

```bash
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d; echo
```

Login:

```text
username: admin
password: output from command above
```

Change the password after logging in.

For better security later, do not expose this port publicly. Use an SSH tunnel instead:

```bash
ssh -L 8080:127.0.0.1:8080 root@SERVER_IP
```

## Step 7: Create The D2 Namespace And Secret

Create the namespace:

```bash
kubectl create namespace d2 --dry-run=client -o yaml | kubectl apply -f -
```

Because the GHCR package is public, you do not need a `ghcr-pull-secret`. Kubernetes can pull this image without registry credentials:

```text
ghcr.io/healthcare-monitoring-system/d2-data-intelligence:latest
```

You still need the app secret because the API, worker, migration job, Postgres, and InfluxDB need runtime credentials.

For local Docker Compose, `.env.example` uses:

```env
DATABASE_URL=postgresql+asyncpg://d2:d2_dev_password@localhost:5431/d2_vitals
DB_USER=d2
DB_PASSWORD=d2_dev_password
DB_NAME=d2_vitals
INFLUX_ADMIN_USER=admin
INFLUX_ADMIN_PASSWORD=dev_influx_admin_change_me
INFLUX_TOKEN=dev-influx-token-change-me
```

For Kubernetes, do not use `localhost:5431`. That address means "connect to Postgres from your laptop or host machine." Inside Kubernetes, the API pod must connect to the Postgres Service:

```text
d2-postgres:5432
```

So the Kubernetes database URL becomes:

```text
postgresql+asyncpg://d2:d2_dev_password@d2-postgres:5432/d2_vitals
```

Create or update the app secret:

```bash
DB_PASSWORD='d2_dev_password'
INFLUX_ADMIN_PASSWORD='dev_influx_admin_change_me'
INFLUX_TOKEN="$(openssl rand -hex 32)"

kubectl create secret generic d2-secrets \
  -n d2 \
  --from-literal=DB_USER=d2 \
  --from-literal=DB_PASSWORD="$DB_PASSWORD" \
  --from-literal=DB_NAME=d2_vitals \
  --from-literal=DATABASE_URL="postgresql+asyncpg://d2:${DB_PASSWORD}@d2-postgres:5432/d2_vitals" \
  --from-literal=INFLUX_ADMIN_USER=admin \
  --from-literal=INFLUX_ADMIN_PASSWORD="$INFLUX_ADMIN_PASSWORD" \
  --from-literal=INFLUX_TOKEN="$INFLUX_TOKEN" \
  --dry-run=client -o yaml | kubectl apply -f -
```

### Kafka (Aiven SSL) certs Secret

For Aiven Kafka with SSL, create a separate Secret named `kafka-certs` and mount it into the pods at `/app/infra/certs` (the manifests in `infra/k8s/base/*-deployment.yaml` expect this).

On your laptop, copy the Aiven certs to the Droplet (example source in repo for local dev is `Kafka stream and database/D2_Group_Consumer/remote_access/certs/`):

```bash
scp ca.pem root@SERVER_IP:/root/ca.pem
scp service.cert root@SERVER_IP:/root/service.cert
scp service.key root@SERVER_IP:/root/service.key
```

On the Droplet, create/update the Secret:

```bash
kubectl -n d2 create secret generic kafka-certs \
  --from-file=ca.pem=/root/ca.pem \
  --from-file=service.cert=/root/service.cert \
  --from-file=service.key=/root/service.key \
  --dry-run=client -o yaml | kubectl apply -f -
```

Then restart API and worker so they pick up the mounted files and env vars:

```bash
kubectl rollout restart deployment/d2-api -n d2
kubectl rollout restart deployment/d2-worker -n d2
```

The values below are already handled by `infra/k8s/base/configmap.yaml`, so they do not need to be added to `d2-secrets`:

```env
API_HOST=0.0.0.0
API_PORT=8000
LOG_LEVEL=INFO
PG_SSL_REQUIRED=false
INFLUX_URL=http://d2-influxdb:8086
INFLUX_ORG=d2
INFLUX_BUCKET=vitals
```

Check the secret exists:

```bash
kubectl get secret d2-secrets -n d2
```

Important: this secret is created manually so real passwords do not go into Git. For a demo, `d2_dev_password` is acceptable. For a shared or public server, change it to a stronger password and use the same password in both `DB_PASSWORD` and `DATABASE_URL`.

## Step 8: Edit The Argo CD Application

In your local repo, edit:

```text
infra/argocd/d2-application.yaml
```

Replace:

```text
https://github.com/Healthcare-Monitoring-System/d2-data-intelligence.git
```

with a different repo URL only if the actual repository name is different.

Commit and push:

```bash
git add infra/argocd/d2-application.yaml
git commit -m "Configure Argo CD application repo"
git push origin main
```

If this GitHub repo is public, you do not need to add repo credentials to Argo CD.
The `repoURL` in `infra/argocd/d2-application.yaml` is enough for Argo CD to read it.
Skip to Step 9.

If your repo is private, do not use a personal GitHub token for shared infrastructure.
Use one of these instead:

- A read-only GitHub deploy key for this repository.
- A dedicated machine/service GitHub account with a fine-grained, read-only token.
- A GitHub App installation managed by the organization.

For a read-only deploy key, generate a key on the Droplet:

```bash
mkdir -p ~/.ssh
chmod 700 ~/.ssh
ssh-keygen -t ed25519 -C "argocd-d2-data-intelligence" -f ~/.ssh/argocd_d2_data_intelligence -N ""
ls -l ~/.ssh/argocd_d2_data_intelligence ~/.ssh/argocd_d2_data_intelligence.pub
cat ~/.ssh/argocd_d2_data_intelligence.pub
```

Then add the public key in GitHub:

```text
GitHub repo -> Settings -> Deploy keys -> Add deploy key
```

Paste the `.pub` key output. Leave write access disabled.

Install the Argo CD CLI on the Droplet if it is not already available:

```bash
curl -sSL -o argocd-linux-amd64 https://github.com/argoproj/argo-cd/releases/latest/download/argocd-linux-amd64
sudo install -m 555 argocd-linux-amd64 /usr/local/bin/argocd
rm argocd-linux-amd64
argocd version --client
```

Open a second SSH session to the Droplet and keep this port-forward running:

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443 --address 127.0.0.1
```

Then, in your original SSH session, log in to Argo CD:

```bash
ARGOCD_ADMIN_PASSWORD=$(kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d)
argocd login 127.0.0.1:8080 --username admin --password "$ARGOCD_ADMIN_PASSWORD" --insecure
```

If port `8080` is already being used, use `8081:443` in the port-forward command and `127.0.0.1:8081` in the login command.

Then connect the private repo to Argo CD with the deploy key:

```bash
ls -l ~/.ssh/argocd_d2_data_intelligence
argocd repo add git@github.com:Healthcare-Monitoring-System/d2-data-intelligence.git --ssh-private-key-path ~/.ssh/argocd_d2_data_intelligence
```

For private repos, set `repoURL` in `infra/argocd/d2-application.yaml` to the same SSH URL:

```yaml
repoURL: git@github.com:Healthcare-Monitoring-System/d2-data-intelligence.git
```

If your organization prefers HTTPS tokens, use a dedicated service account or fine-grained token, not your personal account:

```bash
argocd repo add https://github.com/Healthcare-Monitoring-System/d2-data-intelligence.git --username SERVICE_ACCOUNT_USERNAME --password SERVICE_ACCOUNT_TOKEN
```

For first setup, it may be easier to use a public repo or configure the private repo from the Argo CD UI.

## Step 9: Apply The Argo CD Application

On the Droplet:

```bash
cd ~/d2-data-intelligence
git pull origin main
kubectl apply -f infra/argocd/d2-application.yaml
```

If `kubectl apply` fails while downloading OpenAPI validation data, retry without client-side validation:

```bash
kubectl apply --validate=false --request-timeout=60s -f infra/argocd/d2-application.yaml
```

If that also times out, check the local k3s API server before continuing:

```bash
kubectl get nodes --request-timeout=10s
kubectl get pods -A --request-timeout=10s
systemctl status k3s --no-pager
```

Also check whether the Droplet is out of memory, CPU, or disk:

```bash
free -h
df -h
uptime
journalctl -u k3s -n 100 --no-pager
```

If memory is nearly full and swap is `0B`, add a small swap file to stabilize the single-node Droplet:

```bash
fallocate -l 2G /swapfile
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
cp /etc/fstab /etc/fstab.bak
echo '/swapfile none swap sw 0 0' >> /etc/fstab
free -h
```

For a single-node learning Droplet, restart k3s if the API server keeps timing out:

```bash
systemctl restart k3s
sleep 30
kubectl get nodes --request-timeout=20s
kubectl get pods -A --request-timeout=20s
```

After a restart, some pods may remain `ContainerCreating`, `Init`, `Pending`, or `Terminating` for a few minutes.
Check the pending pods directly:

```bash
kubectl describe pod -n d2 d2-postgres-0 --request-timeout=20s
kubectl describe pod -n kube-system -l app=local-path-provisioner --request-timeout=20s
```

If Argo CD becomes `Unknown` or `Degraded` after the API server recovers, refresh and sync it again:

```bash
argocd app get d2-data-intelligence --refresh
argocd app sync d2-data-intelligence
```

Check Argo CD Application:

```bash
kubectl get applications -n argocd
```

If the sync status is `Unknown`, check the Argo CD condition message:

```bash
kubectl describe application d2-data-intelligence -n argocd
kubectl get application d2-data-intelligence -n argocd -o jsonpath="{range .status.conditions[*]}{.type}{': '}{.message}{'\n'}{end}"
```

Common causes:

- Private repo without Argo CD repo credentials.
- Wrong `repoURL`, branch, or `path` in `infra/argocd/d2-application.yaml`.
- Argo CD is still reconciling the Application.

If the message says `authentication required: Repository not found`, the repo is private or Argo CD cannot access it.
Add the deploy key credentials first, then patch the existing Application to use the same SSH URL:

```bash
argocd repo add git@github.com:Healthcare-Monitoring-System/d2-data-intelligence.git --ssh-private-key-path ~/.ssh/argocd_d2_data_intelligence
kubectl patch application d2-data-intelligence -n argocd --type merge -p '{"spec":{"source":{"repoURL":"git@github.com:Healthcare-Monitoring-System/d2-data-intelligence.git"}}}'
argocd app sync d2-data-intelligence
```

If the repo is public and the condition does not show an error, force a refresh and sync:

```bash
argocd app get d2-data-intelligence
argocd app sync d2-data-intelligence
```

Check D2 resources:

```bash
kubectl get all -n d2
kubectl get pvc -n d2
```

If Argo CD is `Synced` but `Progressing`, inspect the resources that are not ready yet:

```bash
kubectl get pods -n d2 --request-timeout=10s
kubectl describe pod -n d2 -l app=d2-api --request-timeout=10s
kubectl logs -n d2 deploy/d2-api --tail=100 --request-timeout=10s
kubectl logs -n d2 job/d2-migrate --tail=100 --request-timeout=10s
```

Run these one at a time. If a command appears stuck, press `Ctrl+C` and rerun it with the timeout form above.

Common first-run causes:

- The migration job is still running.
- The API readiness probe at `/ready` is waiting for database checks to pass.
- The API liveness probe is restarting the pod because `/health` checks an unavailable optional dependency.
- The latest image is still pulling or starting.

If API logs show `health Kafka check failed` and pod events show `Liveness probe failed`, make sure the deployed manifest uses `/live` for liveness:

```bash
kubectl get deployment d2-api -n d2 -o jsonpath='{.spec.template.spec.containers[0].livenessProbe.httpGet.path}{"\n"}'
```

Expected:

```text
/live
```

## Step 10: Run Migration Job

The starter manifests include a Kubernetes Job called `d2-migrate`.

Check it:

```bash
kubectl get jobs -n d2
kubectl logs -n d2 job/d2-migrate
```

If you need to rerun it after code changes:

```bash
kubectl delete job d2-migrate -n d2
kubectl apply -f infra/k8s/base/migrate-job.yaml -n d2
```

## Step 11: Check API And Worker

Check pods:

```bash
kubectl get pods -n d2
```

API logs:

```bash
kubectl logs -n d2 deploy/d2-api --tail=100
```

Worker logs:

```bash
kubectl logs -n d2 deploy/d2-worker --tail=100
```

Port-forward API:

```bash
kubectl port-forward -n d2 svc/d2-api 8000:8000 --address 127.0.0.1
```

Keep that command running. It will occupy the terminal and print messages like `Handling connection for 8000`.

In a second Droplet SSH session, run:

```bash
curl http://127.0.0.1:8000/live
curl http://127.0.0.1:8000/ready
curl http://127.0.0.1:8000/health
```

Or run the port-forward in the background:

```bash
kubectl port-forward -n d2 svc/d2-api 8000:8000 --address 127.0.0.1 >/tmp/d2-api-port-forward.log 2>&1 &
curl http://127.0.0.1:8000/live
```

Expected:

- `/live` returns 200 if the API process is running.
- `/ready` returns 200 if the API can connect to Postgres.
- `/health` may return 503 until Kafka and other optional dependencies are configured.

The `d2-api` Service is `ClusterIP`, so `curl http://SERVER_IP:8000/...` will not work unless you are actively running a public port-forward or exposing the service with NodePort, LoadBalancer, or an ingress.

## Step 12: Team Deployment Workflow After This

After Argo CD is working, do not deploy by SSHing and running Docker Compose.
Do not edit files directly on the server as the normal workflow.
The server should pull from Git and Argo CD should apply the desired state.

Use this flow:

```text
developer creates branch
developer pushes branch
team reviews PR
merge into main
GitHub Actions builds and pushes the latest image
Argo CD syncs Kubernetes manifests automatically
```

Team rules:

- App/API/worker changes go through branches and pull requests.
- Kubernetes manifest changes go through `infra/k8s/base` and Argo CD.
- Database schema changes should be new migration files such as `src/d2/db/migrations/0002_add_table.sql`.
- Do not change live tables manually unless the team agrees and records what changed.
- Do not rerun destructive migrations on data you want to keep.
- Do not commit real passwords, tokens, kubeconfigs, or private keys.

Because the manifests use `latest`, Kubernetes may not restart pods from an image-only change unless the manifests changed too. If your code changed but the Kubernetes YAML did not, restart the deployments after the GitHub Action finishes:

```bash
kubectl rollout restart deployment/d2-api -n d2
kubectl rollout restart deployment/d2-worker -n d2
```

Check the rollout:

```bash
kubectl rollout status deployment/d2-api -n d2 --timeout=5m
kubectl rollout status deployment/d2-worker -n d2 --timeout=5m
```

## Deploy D4 Keycloak Through Argo CD

The D4 platform repo has its canonical Kubernetes base at:

```text
d4-platform-devops/infra/k8s/base
```

For this droplet, the live Argo CD application reads the mirrored manifests from the already-connected D2 infra repo:

```text
d2-data-intelligence/infra/k8s/d4-platform-devops
```

This lightweight droplet setup runs D4 Keycloak as one pod using Keycloak's dev storage. It avoids a separate `keycloak-postgres` pod to keep memory usage lower on the small k3s node.

Create the D4 Keycloak Secret once on the droplet:

```bash
KEYCLOAK_ADMIN_PASSWORD="$(openssl rand -base64 24 | tr -d '=+/' | cut -c1-24)"

kubectl create secret generic d4-keycloak-secrets \
  -n d2 \
  --from-literal=KEYCLOAK_ADMIN=admin \
  --from-literal=KEYCLOAK_ADMIN_PASSWORD="$KEYCLOAK_ADMIN_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -
```

Then apply the Argo CD application from this repo:

```bash
kubectl apply -f infra/argocd/d4-platform-devops-application.yaml
```

Check it:

```bash
kubectl get application d4-platform-devops -n argocd
kubectl get pods -n d2 -l app=keycloak
kubectl get svc keycloak -n d2
```

Expected D4 pod shape:

```text
keycloak-...   1/1   Running
```

Keycloak is exposed on:

```text
http://SERVER_IP:30080
```

## Step 13: SQL Access For The Team

Team members need SSH access before they can use server-side Kubernetes or database tunnels.
Do not share a server password. Prefer SSH keys.

Basic SSH command:

```bash
ssh root@139.59.66.194
```

To grant someone access, ask them for their public key, usually `~/.ssh/id_ed25519.pub`, then add it on the server:

```bash
mkdir -p /root/.ssh
chmod 700 /root/.ssh
nano /root/.ssh/authorized_keys
chmod 600 /root/.ssh/authorized_keys
```

Paste one public key per line. Do not ask teammates for private keys.
For stronger isolation later, create separate Linux users instead of sharing `root`.

Prefer using the API for application workflows. Use direct SQL for debugging, reporting, seed data, or planned database work.
Do not open Postgres port `5432` publicly.

The compact helper script is:

```bash
scripts/d2_server_access.sh status
scripts/d2_server_access.sh api
scripts/d2_server_access.sh postgres-shell
scripts/d2_server_access.sh postgres-forward
scripts/d2_server_access.sh postgres-creds
scripts/d2_server_access.sh influx-forward
scripts/d2_server_access.sh influx-creds
```

For Postgres GUI access, run this locally and keep it open:

```bash
scripts/d2_server_access.sh postgres-forward
```

In another local terminal, get the credentials:

```bash
scripts/d2_server_access.sh postgres-creds
```

Then connect the SQL client to host `127.0.0.1` and the printed port.

For InfluxDB UI/API access, run this locally and keep it open:

```bash
scripts/d2_server_access.sh influx-forward
```

In another local terminal, get the InfluxDB URL, org, bucket, admin login, and token:

```bash
scripts/d2_server_access.sh influx-creds
```

Then open `http://127.0.0.1:18086` or use the printed token with an InfluxDB client.

## Deploy ML model checkpoints (MLP/LSTM)

By default, the D2 Docker image does **not** bundle `.pt` checkpoint files. The worker expects them under:

```text
/app/checkpoints
```

The Kubernetes manifests mount a server directory into that path:

```text
/var/lib/d2/checkpoints  (Droplet host)
  -> /app/checkpoints    (inside d2-worker container)
```

### Step A: Copy the `.pt` files onto the Droplet

You need the two checkpoint files:

- `checkpoints/risk_level_mlp.pt`
- `checkpoints/risk_level_lstm_vitaldb.pt`

These are **not committed to git**. Get them from your team’s model artifact location (for example: a shared Drive, GitHub Release assets, or an object-storage bucket) and place them in your local `checkpoints/` folder before continuing.

First, create the checkpoints directory on the server and set permissions:

```bash
ssh root@SERVER_IP "mkdir -p /var/lib/d2/checkpoints && chown -R 1000:1000 /var/lib/d2/checkpoints && chmod -R 755 /var/lib/d2/checkpoints"
```

Then from your **laptop**, copy the model files to the server:

```bash
scp checkpoints/risk_level_mlp.pt root@SERVER_IP:/var/lib/d2/checkpoints/
scp checkpoints/risk_level_lstm_vitaldb.pt root@SERVER_IP:/var/lib/d2/checkpoints/
```

### Step B: Restart the worker to load models

```bash
kubectl rollout restart deployment/d2-worker -n d2
kubectl rollout status deployment/d2-worker -n d2 --timeout=5m
```

Confirm the files are visible and the worker loaded them:

```bash
kubectl exec -n d2 deploy/d2-worker -- ls -la /app/checkpoints
kubectl logs -n d2 deploy/d2-worker --tail=200
```

Option A: run `psql` inside the Postgres pod:

```bash
DB_USER=$(kubectl get secret d2-secrets -n d2 -o jsonpath='{.data.DB_USER}' | base64 -d)
DB_NAME=$(kubectl get secret d2-secrets -n d2 -o jsonpath='{.data.DB_NAME}' | base64 -d)
kubectl exec -it -n d2 d2-postgres-0 -- psql -U "$DB_USER" -d "$DB_NAME"
```

Useful SQL:

```sql
\dt
SELECT COUNT(*) FROM patients;
SELECT COUNT(*) FROM alerts;
SELECT COUNT(*) FROM model_predictions;
```

Option B: port-forward Postgres for a local `psql` or GUI client.

On the server:

```bash
kubectl port-forward -n d2 svc/d2-postgres 5432:5432 --address 127.0.0.1
```

In another SSH session on the server:

```bash
DB_USER=$(kubectl get secret d2-secrets -n d2 -o jsonpath='{.data.DB_USER}' | base64 -d)
DB_PASSWORD=$(kubectl get secret d2-secrets -n d2 -o jsonpath='{.data.DB_PASSWORD}' | base64 -d)
DB_NAME=$(kubectl get secret d2-secrets -n d2 -o jsonpath='{.data.DB_NAME}' | base64 -d)
PGPASSWORD="$DB_PASSWORD" psql -h 127.0.0.1 -p 5432 -U "$DB_USER" -d "$DB_NAME"
```

For a laptop SQL GUI, keep the server-side `kubectl port-forward` running, then create an SSH tunnel from the laptop:

```bash
ssh -L 5432:127.0.0.1:5432 root@139.59.66.194
```

Connect the SQL client to:

```text
Host: 127.0.0.1
Port: 5432
Database: d2_vitals
User: d2
Password: value from d2-secrets
```

Only share database credentials with teammates who actually need SQL access.

## Troubleshooting

See why pods are failing:

```bash
kubectl describe pod POD_NAME -n d2
kubectl logs POD_NAME -n d2
```

Check events:

```bash
kubectl get events -n d2 --sort-by=.lastTimestamp
```

Check Argo CD sync status:

```bash
kubectl describe application d2-data-intelligence -n argocd
```

Restart API:

```bash
kubectl rollout restart deployment/d2-api -n d2
```

Restart worker:

```bash
kubectl rollout restart deployment/d2-worker -n d2
```

Delete and recreate everything managed by Argo CD:

```bash
kubectl delete application d2-data-intelligence -n argocd
```

Be careful with Postgres persistent volume data. Do not delete PVCs unless everyone agrees.

## What To Improve Later

- Use managed Postgres instead of in-cluster Postgres.
- Use managed Kafka instead of in-cluster Kafka.
- Add Ingress and HTTPS.
- Add GitHub Actions to build and push Docker images.
- Use Sealed Secrets or External Secrets instead of manually created Kubernetes Secrets.
- Add resource limits for CPU and memory.
- Add separate `dev`, `staging`, and `prod` overlays.

## References

- k3s quick start: https://docs.k3s.io/quick-start
- Argo CD getting started: https://argo-cd.readthedocs.io/en/release-3.4/getting_started/
- Docker push images: https://docs.docker.com/docker-hub/repos/manage/hub-images/push/
