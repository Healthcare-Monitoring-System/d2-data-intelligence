# EC2 k3s Operations

Use this guide to manage the D2 data intelligence stack on the AWS EC2 k3s server.

## Cluster Basics

From your laptop, SSH to the EC2 server as the `ubuntu` user. Replace `EC2_PUBLIC_IP` with the instance IP you were given.

```bash
ssh ubuntu@EC2_PUBLIC_IP
```

Or add an SSH config entry (recommended) and use the `ec2` host alias:

```sshconfig
Host ec2
    HostName EC2_PUBLIC_IP
    User ubuntu
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
```

Shared values (replace placeholders):

```text
EC2 public IP: EC2_PUBLIC_IP
Kubernetes namespace: d2
Argo CD namespace: argocd
Argo CD app: d2-data-intelligence
API deployment: d2-api
Worker deployment: d2-worker
PostgreSQL service: d2-postgres
InfluxDB service: d2-influxdb
Migration job: d2-migrate
```

After you are logged into the EC2 server, run the rest of the server commands directly. Use `sudo kubectl` unless you have copied the kubeconfig for your user.

## Add Developer SSH Access

Use the same Linux user for every developer:

```text
ubuntu
```

Do not send anyone your `.pem` private key, and do not ask for a teammate's private key. Each developer keeps their own private key on their laptop. Add only their public SSH key to the existing `ubuntu` user.

### Step 1: Ask for their public key only

Ask the developer to run this on their laptop:

```bash
cat ~/.ssh/id_ed25519.pub
```

They should send output like:

```text
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIxxxxx tharaka
```

### Step 2: Add their key to the ubuntu user

Run this on the EC2 instance:

```bash
sudo mkdir -p /home/ubuntu/.ssh
sudo nano /home/ubuntu/.ssh/authorized_keys
```

Paste their public key on a new line, then save with `CTRL + O`, `Enter`, `CTRL + X`.

Fix permissions:

```bash
sudo chown -R ubuntu:ubuntu /home/ubuntu/.ssh
sudo chmod 700 /home/ubuntu/.ssh
sudo chmod 600 /home/ubuntu/.ssh/authorized_keys
```

### Step 3: They connect

They use:

```bash
ssh ubuntu@52.77.254.88
```

Or they can add this to their own `~/.ssh/config`:

```sshconfig
Host ec2
    HostName 52.77.254.88
    User ubuntu
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
```

Then connect with:

```bash
ssh ec2
```

## Check Status

```bash
sudo kubectl get applications -n argocd
sudo kubectl get app d2-data-intelligence -n argocd
sudo kubectl get pods -n d2 -o wide
sudo kubectl get svc -n d2
sudo kubectl get pvc -n d2
sudo kubectl get secret -n d2
```

The normal pod set includes:

```text
d2-api
d2-worker
d2-postgres-0
d2-influxdb-0
d2-migrate
```

## Open ArgoCD And Grafana UIs

ArgoCD and Grafana are kept private. Do not expose them with AWS security group rules. Use SSH port forwarding from your laptop and keep the tunnel terminal open while using the UI.

### ArgoCD

Run this from your laptop (replace `EC2_PUBLIC_IP`):

```bash
ssh -L 18443:127.0.0.1:18443 ubuntu@EC2_PUBLIC_IP "sudo kubectl -n argocd port-forward svc/argocd-server 18443:443 --address 127.0.0.1"
```

Open:

```text
https://localhost:18443
```

Login:

```text
Username: admin
Password: value from the command below
```

Read the ArgoCD admin password. Log in to the EC2 server and run:

```bash
sudo kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d; echo
```

If local port `18443` is already in use, use `18444` instead:

```bash
ssh -L 18444:127.0.0.1:18444 ubuntu@EC2_PUBLIC_IP "sudo kubectl -n argocd port-forward svc/argocd-server 18444:443 --address 127.0.0.1"
```

Then open:

```text
https://localhost:18444
```

### Grafana

Run this from your laptop (replace `EC2_PUBLIC_IP`):

```bash
ssh -L 13000:127.0.0.1:13000 ubuntu@EC2_PUBLIC_IP "sudo kubectl -n monitoring port-forward svc/monitoring-grafana 13000:80 --address 127.0.0.1"
```

Open:

```text
http://localhost:13000
```

Read Grafana credentials from the server. Log in to the EC2 server and run:

```bash
sudo kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-user}' | base64 -d; echo
sudo kubectl -n monitoring get secret monitoring-grafana -o jsonpath='{.data.admin-password}' | base64 -d; echo
```

If local port `13000` is already in use, use `13001` instead:

```bash
ssh -L 13001:127.0.0.1:13001 ubuntu@EC2_PUBLIC_IP "sudo kubectl -n monitoring port-forward svc/monitoring-grafana 13001:80 --address 127.0.0.1"
```

Then open:

```text
http://localhost:13001
```

## Logs

API logs:

```bash
sudo kubectl logs -n d2 deploy/d2-api -f --tail=100
```

Worker logs:

```bash
sudo kubectl logs -n d2 deploy/d2-worker -f --tail=100
```

PostgreSQL logs:

```bash
sudo kubectl logs -n d2 pod/d2-postgres-0 --tail=100
```

InfluxDB logs:

```bash
sudo kubectl logs -n d2 pod/d2-influxdb-0 --tail=100
```

Migration job logs:

```bash
sudo kubectl logs -n d2 job/d2-migrate --tail=100
```

Describe failing pods and recent events:

```bash
sudo kubectl describe pod -n d2 -l app=d2-api
sudo kubectl describe pod -n d2 -l app=d2-worker
sudo kubectl get events -n d2 --sort-by=.lastTimestamp | tail -80
```

## Restart Or Sync

Restart API and worker:

```bash
sudo kubectl rollout restart deployment/d2-api -n d2
sudo kubectl rollout restart deployment/d2-worker -n d2
sudo kubectl rollout status deployment/d2-api -n d2 --timeout=300s
sudo kubectl rollout status deployment/d2-worker -n d2 --timeout=300s
```

Ask Argo CD to refresh and reconcile D2. The app has automated sync enabled.

```bash
sudo kubectl annotate app d2-data-intelligence -n argocd argocd.argoproj.io/refresh=hard --overwrite
sudo kubectl get app d2-data-intelligence -n argocd
```

Rerun the migration job:

```bash
sudo kubectl delete job d2-migrate -n d2 --ignore-not-found=true
sudo kubectl annotate app d2-data-intelligence -n argocd argocd.argoproj.io/refresh=hard --overwrite
sudo kubectl logs -n d2 job/d2-migrate --tail=100
```

## Health Checks

Run internal cluster checks:

```bash
sudo kubectl run d2-health-check --rm -i --restart=Never --image=curlimages/curl:8.17.0 -- sh -c "curl -fsS http://d2-api.d2.svc.cluster.local:8000/live && echo; curl -fsS http://d2-api.d2.svc.cluster.local:8000/ready && echo"
```

Port-forward the D2 API to your laptop:

```bash
ssh -L 18000:127.0.0.1:18000 ubuntu@52.77.254.88 "sudo kubectl -n d2 port-forward svc/d2-api 18000:8000 --address 127.0.0.1"
```

Then open:

```text
http://127.0.0.1:18000/live
http://127.0.0.1:18000/ready
http://127.0.0.1:18000/docs
```

Press `Ctrl+C` to close the tunnel.

## Database Port Forwarding

Use these tunnels for database tools such as DBeaver, TablePlus, psql, or the InfluxDB UI. Keep the terminal running while you work.

The EC2 server also runs persistent localhost-only forwarding services:

```text
EC2 127.0.0.1:15432 -> Kubernetes svc/d2-postgres:5432
EC2 127.0.0.1:18086 -> Kubernetes svc/d2-influxdb:8086
```

Check them from the EC2 server:

```bash
sudo systemctl status d2-postgres-port-forward d2-influxdb-port-forward
sudo ss -lntp | grep -E ':(15432|18086)\b'
```

Recommended developer tunnel from laptop:

```bash
ssh -N -L 15432:127.0.0.1:15432 -L 18086:127.0.0.1:18086 ubuntu@52.77.254.88
```

Then configure local database software to connect to `127.0.0.1:15432` for PostgreSQL or `127.0.0.1:18086` for InfluxDB.

PostgreSQL:

```bash
ssh -L 15432:127.0.0.1:15432 ubuntu@52.77.254.88 "sudo kubectl -n d2 port-forward svc/d2-postgres 15432:5432 --address 127.0.0.1"
```

PostgreSQL connection settings:

```text
Host: 127.0.0.1
Port: 15432
Database: d2_vitals
Username: value of DB_USER from d2-secrets
Password: value of DB_PASSWORD from d2-secrets
```

Read the database credentials:

```bash
sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.DB_USER}' | base64 -d; echo
sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.DB_NAME}' | base64 -d; echo
sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.DB_PASSWORD}' | base64 -d; echo
```

InfluxDB:

```bash
ssh -L 18086:127.0.0.1:18086 ubuntu@52.77.254.88 "sudo kubectl -n d2 port-forward svc/d2-influxdb 18086:8086 --address 127.0.0.1"
```

Then open:

```text
http://127.0.0.1:18086
```

Read the InfluxDB credentials:

```bash
sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.INFLUX_ADMIN_USER}' | base64 -d; echo
sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.INFLUX_ADMIN_PASSWORD}' | base64 -d; echo
sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.INFLUX_TOKEN}' | base64 -d; echo
```

InfluxDB defaults from the Kubernetes config:

```text
Org: d2
Bucket: vitals
```

## Public Database Access (Cloudflare DNS + NodePort)

If you must expose PostgreSQL and InfluxDB publicly, this repo now includes **NodePort** services. This will publish the DBs on the EC2 public IP with fixed ports. **Use strong credentials and restrict inbound traffic by IP whenever possible.**

### 1) Apply the NodePort services

These manifests are already in the base kustomization:

- d2-postgres-public (nodePort **30432**)
- d2-influxdb-public (nodePort **30886**)

Trigger a sync so ArgoCD applies them:

```bash
sudo kubectl annotate app d2-data-intelligence -n argocd argocd.argoproj.io/refresh=hard --overwrite
sudo kubectl get svc -n d2 | grep d2-.*public
```

Expected services:

```text
d2-postgres-public   NodePort   ...   5432:30432/TCP
d2-influxdb-public   NodePort   ...   8086:30886/TCP
```

### 2) Open firewall / security group

Allow inbound TCP on **30432** (Postgres) and **30886** (InfluxDB) to your EC2 instance.

If UFW is enabled on the instance, you can add allow rules (adjust CIDR if you want to restrict to specific IPs):

```bash
sudo ufw allow 30432/tcp
sudo ufw allow 30886/tcp
sudo ufw status
```

### 3) Cloudflare DNS entries

Cloudflare must be **DNS only** (grey cloud) for raw TCP. Add A records:

```text
pg.<your-domain>     A   EC2_PUBLIC_IP   DNS only
influx.<your-domain> A   EC2_PUBLIC_IP   DNS only
```

If you have IPv6, add AAAA records too.

### 4) Connection strings

PostgreSQL (psql or clients):

```text
Host: pg.<your-domain>
Port: 30432
Database: d2_vitals
Username: value of DB_USER in d2-secrets
Password: value of DB_PASSWORD in d2-secrets
```

InfluxDB UI:

```text
http://influx.<your-domain>:30886
```

InfluxDB API token (required for writes/queries):

```text
INFLUX_TOKEN from d2-secrets
```

### Notes

- Cloudflare does not proxy TCP unless you use Spectrum. Use DNS-only records.
- Keep PostgreSQL SSL/TLS enabled for internet access and prefer allow-listing trusted IPs.

## InfluxDB Without Port (Ingress on 80/443)

The repo now includes an InfluxDB ingress so you can use `http://influx.medipulse.life/` or `https://influx.medipulse.life/` (if TLS is configured).

### 1) Apply the ingress

```bash
sudo kubectl annotate app d2-data-intelligence -n argocd argocd.argoproj.io/refresh=hard --overwrite
sudo kubectl get ingress -n d2 | grep d2-influxdb
```

### 2) Cloudflare DNS (HTTP/HTTPS)

Add or confirm the `A` record for `influx.medipulse.life` points to the EC2 public IP.

```text
influx.medipulse.life   A   EC2_PUBLIC_IP
```

You may use **DNS only** until TLS is confirmed, then switch to proxied if desired.

### 3) AWS Security Group (recommended)

Instead of UFW, open ports in the EC2 **security group**:

1. EC2 → Instances → select your instance
2. Security → click the attached security group
3. Inbound rules → Edit inbound rules
4. Add rules:
    - HTTP  (TCP 80)   Source: your IP or 0.0.0.0/0
    - HTTPS (TCP 443)  Source: your IP or 0.0.0.0/0
5. Save

If you still need the NodePort exposure, also allow TCP 30432 and 30886.

### 4) Quick checks

From the EC2 node:

```bash
curl -fsS http://127.0.0.1:8086/health
```

From your laptop:

```bash
curl -fsS http://influx.medipulse.life/health
```

## PostgreSQL Without Port (LoadBalancer on 5432)

PostgreSQL is not HTTP, so there is no web ingress for it. To avoid specifying a custom port, this repo includes a **LoadBalancer** service that binds **5432** on the node. On k3s, the `EXTERNAL-IP` may stay `<pending>`, but k3s uses **klipper-lb** to open **5432** on the node anyway.

### 1) Apply the LoadBalancer service

```bash
sudo kubectl annotate app d2-data-intelligence -n argocd argocd.argoproj.io/refresh=hard --overwrite
sudo kubectl get svc -n d2 | grep d2-postgres-lb
```

Confirm the node is listening on 5432:

```bash
sudo ss -lntp | grep ':5432'
```

Expected:

```text
d2-postgres-lb   LoadBalancer   ...   5432:...../TCP
```

### 2) AWS security group

Open inbound TCP **5432** to your EC2 instance (restrict to your team IPs if possible).

### 3) Cloudflare DNS

Add an A record (DNS only):

```text
pg.<your-domain>   A   EC2_PUBLIC_IP   DNS only
```

### 4) Connect with psql

Get credentials from the Kubernetes secret:

```bash
sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.DB_USER}' | base64 -d; echo
sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.DB_NAME}' | base64 -d; echo
sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.DB_PASSWORD}' | base64 -d; echo
```

Then connect (default port 5432, no explicit port needed):

```bash
psql -h pg.<your-domain> -U <DB_USER> -d <DB_NAME>
```

If SSL is not configured on Postgres, set:

```bash
PGSSLMODE=disable psql -h pg.<your-domain> -U <DB_USER> -d <DB_NAME>
```

Once connected, you can run SQL:

```sql
\dt
SELECT now();
SELECT * FROM patients LIMIT 5;
```

## Kafka Certs And Model Files

Check that the Kafka certificate secret exists:

```bash
sudo kubectl get secret kafka-certs -n d2
```

Check model checkpoints on the node:

```bash
sudo find /var/lib/d2/checkpoints -maxdepth 1 -type f -printf '%f %s bytes\n'
```

## Useful Debug Commands

```bash
sudo kubectl top pods -n d2
sudo kubectl top node
sudo kubectl describe app d2-data-intelligence -n argocd
sudo kubectl get deploy/d2-api -n d2 -o yaml
```
