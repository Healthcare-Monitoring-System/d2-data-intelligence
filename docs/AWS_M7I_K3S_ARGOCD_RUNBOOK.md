# AWS m7i.large k3s and Argo CD Runbook

This is the AWS EC2 version of the deployment guide for D2.

Use this instead of the Droplet runbook when the small Droplet is memory-starved or Kubernetes keeps timing out.

The target setup is:

```text
GitHub -> Argo CD -> k3s on EC2 -> D2 API, worker, Postgres
```

## Automated Bootstrap

After the repo is on the EC2 instance, you can run the AWS setup with one command:

```bash
sudo bash scripts/aws_m7i_k3s_argocd_bootstrap.sh
```

For a private GitHub repo, the script generates a read-only deploy key and pauses so you can add the `.pub` key in GitHub:

```text
GitHub repo -> Settings -> Deploy keys -> Add deploy key
```

Then press `ENTER` in the terminal and the script continues.

Useful optional overrides:

```bash
DB_PASSWORD='strong-password' sudo -E bash scripts/aws_m7i_k3s_argocd_bootstrap.sh
CREATE_SWAP=false sudo -E bash scripts/aws_m7i_k3s_argocd_bootstrap.sh
APP_WAIT_SECONDS=900 sudo -E bash scripts/aws_m7i_k3s_argocd_bootstrap.sh
```

If the GitHub Container Registry image is private, use an organization or service account token:

```bash
GHCR_USERNAME='service-account' GHCR_TOKEN='token' sudo -E bash scripts/aws_m7i_k3s_argocd_bootstrap.sh
```

The rest of this runbook shows the same setup manually, step by step.

## Instance Size

Use an EC2 `m7i.large` instance.

AWS lists `m7i.large` as:

- 2 vCPU
- 8 GiB memory
- EBS-only storage
- Up to 12.5 Gbps network bandwidth
- Up to 10 Gbps EBS bandwidth

This is much more comfortable than a 2 GB Droplet for k3s, Argo CD, Postgres, API, and worker pods.

## Step 1: Create The EC2 Instance

Recommended settings:

```text
AMI: Ubuntu Server 24.04 LTS x86_64, or Ubuntu Server 22.04 LTS x86_64
Instance type: m7i.large
Root volume: 40-60 GiB gp3
Public IP: enabled
```

Security group:

```text
Inbound SSH 22: your IP only
Inbound app/API ports: do not open at first
Outbound: allow all
```

Use SSH tunnels and Kubernetes port-forwarding for first setup. Avoid exposing Argo CD or the API publicly until auth, TLS, and firewall rules are deliberate.

SSH into the instance:

```bash
ssh -i /path/to/key.pem ubuntu@EC2_PUBLIC_IP
```

Become root for the rest of the guide:

```bash
sudo -i
```

## Step 2: Install Base Tools

```bash
apt-get update
apt-get install -y curl git jq ca-certificates
```

Optional but useful on a single-node lab server:

```bash
fallocate -l 2G /swapfile
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
cp /etc/fstab /etc/fstab.bak
echo '/swapfile none swap sw 0 0' >> /etc/fstab
free -h
```

## Step 3: Prepare GitHub Access

The Argo CD Application uses this SSH repo URL:

```text
git@github.com:Healthcare-Monitoring-System/d2-data-intelligence.git
```

If the repo is private, create a read-only deploy key on the EC2 instance:

```bash
mkdir -p ~/.ssh
chmod 700 ~/.ssh
ssh-keygen -t ed25519 -C "argocd-aws-d2-data-intelligence" -f ~/.ssh/argocd_d2_data_intelligence -N ""
cat ~/.ssh/argocd_d2_data_intelligence.pub
```

Add the `.pub` key in GitHub:

```text
GitHub repo -> Settings -> Deploy keys -> Add deploy key
```

Leave write access disabled.

Add GitHub to known hosts:

```bash
ssh-keyscan github.com >> ~/.ssh/known_hosts
chmod 600 ~/.ssh/known_hosts
```

Clone the repo:

```bash
cd ~
GIT_SSH_COMMAND='ssh -i ~/.ssh/argocd_d2_data_intelligence' git clone git@github.com:Healthcare-Monitoring-System/d2-data-intelligence.git
cd ~/d2-data-intelligence
```

If the repo is public, HTTPS clone also works:

```bash
git clone https://github.com/Healthcare-Monitoring-System/d2-data-intelligence.git
cd ~/d2-data-intelligence
```

## Step 4: Install k3s

Install k3s without Traefik to keep the first setup smaller and quieter:

```bash
curl -sfL https://get.k3s.io | sh -s - --disable traefik
```

Check the node:

```bash
kubectl get nodes
kubectl get pods -A
```

Expected result:

```text
d2-host or ip-* node is Ready
kube-system pods are Running
```

## Step 5: Install Argo CD

```bash
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
```

Wait until the Argo CD pods are running:

```bash
kubectl get pods -n argocd -w
```

Press `Ctrl+C` after the pods are ready.

## Step 6: Install And Log In With The Argo CD CLI

Install the CLI:

```bash
curl -sSL -o argocd-linux-amd64 https://github.com/argoproj/argo-cd/releases/latest/download/argocd-linux-amd64
install -m 555 argocd-linux-amd64 /usr/local/bin/argocd
rm argocd-linux-amd64
argocd version --client
```

Open a second SSH session to the EC2 instance and keep this running:

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443 --address 127.0.0.1
```

In the first SSH session, log in:

```bash
ARGOCD_ADMIN_PASSWORD=$(kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d)
argocd login 127.0.0.1:8080 --username admin --password "$ARGOCD_ADMIN_PASSWORD" --insecure
```

## Step 7: Add The Private Repo To Argo CD

Skip this step if the repo is public and the Application uses an HTTPS `repoURL`.

For the current private-repo setup, add the SSH repo credential:

```bash
argocd repo add git@github.com:Healthcare-Monitoring-System/d2-data-intelligence.git --ssh-private-key-path ~/.ssh/argocd_d2_data_intelligence
```

Verify:

```bash
argocd repo list
```

## Step 8: Create D2 Secrets

Create the namespace and runtime secret before syncing the app:

```bash
DB_PASSWORD='change-this-password'
INFLUX_ADMIN_PASSWORD='change-this-influx-password'
INFLUX_TOKEN="$(openssl rand -hex 32)"

kubectl create namespace d2 --dry-run=client -o yaml | kubectl apply -f -
kubectl create secret generic d2-secrets -n d2 \
  --from-literal=DB_USER=d2 \
  --from-literal=DB_PASSWORD="$DB_PASSWORD" \
  --from-literal=DB_NAME=d2_vitals \
  --from-literal=DATABASE_URL="postgresql+asyncpg://d2:${DB_PASSWORD}@d2-postgres:5432/d2_vitals" \
  --from-literal=INFLUX_ADMIN_USER=admin \
  --from-literal=INFLUX_ADMIN_PASSWORD="$INFLUX_ADMIN_PASSWORD" \
  --from-literal=INFLUX_TOKEN="$INFLUX_TOKEN" \
  --dry-run=client -o yaml | kubectl apply -f -
```

Check it exists:

```bash
kubectl get secret d2-secrets -n d2
```

Keep the Postgres password value consistent in `DB_PASSWORD` and `DATABASE_URL`.

## Step 9: Apply The Argo CD Application

Make sure `infra/argocd/d2-application.yaml` uses the SSH URL for private repos:

```yaml
repoURL: git@github.com:Healthcare-Monitoring-System/d2-data-intelligence.git
```

Apply the Application:

```bash
cd ~/d2-data-intelligence
git pull origin main
kubectl apply --validate=false --request-timeout=60s -f infra/argocd/d2-application.yaml
```

Sync:

```bash
argocd app get d2-data-intelligence --refresh
argocd app sync d2-data-intelligence
```

Check:

```bash
kubectl get applications -n argocd
kubectl get all -n d2
kubectl get pvc -n d2
```

## Step 10: Debug First Sync

If Argo CD shows `Unknown`, inspect the condition:

```bash
kubectl describe application d2-data-intelligence -n argocd
kubectl get application d2-data-intelligence -n argocd -o jsonpath="{range .status.conditions[*]}{.type}{': '}{.message}{'\n'}{end}"
```

If it says `authentication required: Repository not found`, Argo CD cannot read the private repo.
Re-add the repo credential and sync again:

```bash
argocd repo add git@github.com:Healthcare-Monitoring-System/d2-data-intelligence.git --ssh-private-key-path ~/.ssh/argocd_d2_data_intelligence
argocd app sync d2-data-intelligence
```

If pods are not ready:

```bash
kubectl get pods -n d2 --request-timeout=20s
kubectl describe pod -n d2 -l app=d2-api --request-timeout=20s
kubectl logs -n d2 deploy/d2-api --tail=100 --request-timeout=20s
kubectl logs -n d2 job/d2-migrate --tail=100 --request-timeout=20s
```

If API logs show `health Kafka check failed` and pod events show `Liveness probe failed`, confirm liveness uses `/live`:

```bash
kubectl get deployment d2-api -n d2 -o jsonpath='{.spec.template.spec.containers[0].livenessProbe.httpGet.path}{"\n"}'
```

Expected:

```text
/live
```

If the image cannot be pulled from GHCR, make the GHCR package public or create an image pull secret using an organization/service account token.
Do not use a personal token for shared infrastructure.

## Step 11: Access The API

From the EC2 instance, port-forward the API:

```bash
kubectl port-forward svc/d2-api -n d2 8000:8000 --address 127.0.0.1
```

From your laptop, use an SSH tunnel:

```bash
ssh -i /path/to/key.pem -L 8000:127.0.0.1:8000 ubuntu@EC2_PUBLIC_IP
```

Then open:

```text
http://127.0.0.1:8000/live
http://127.0.0.1:8000/health
http://127.0.0.1:8000/ready
```

Port-forward InfluxDB from the EC2 instance:

```bash
kubectl port-forward svc/d2-influxdb -n d2 8086:8086 --address 127.0.0.1
```

From your laptop, use an SSH tunnel:

```bash
ssh -i /path/to/key.pem -L 8086:127.0.0.1:8086 ubuntu@EC2_PUBLIC_IP
```

Then open:

```text
http://127.0.0.1:8086
```

## Step 12: Routine Operations

Check Argo CD:

```bash
argocd app get d2-data-intelligence
kubectl get applications -n argocd
```

Check D2:

```bash
kubectl get all -n d2
kubectl logs -n d2 deploy/d2-api --tail=100
kubectl logs -n d2 deploy/d2-worker --tail=100
```

Restart the API or worker:

```bash
kubectl rollout restart deployment/d2-api -n d2
kubectl rollout restart deployment/d2-worker -n d2
```

Rerun the migration job:

```bash
kubectl delete job d2-migrate -n d2
argocd app sync d2-data-intelligence
kubectl logs -n d2 job/d2-migrate --tail=100
```

## Notes

- Keep only SSH open while testing.
- Prefer SSH tunnels over public ports for Argo CD and the API.
- Use deploy keys or service accounts for GitHub access.
- Do not commit Kubernetes secrets.
- If AWS cost matters, stop or terminate the instance when you are done testing.
