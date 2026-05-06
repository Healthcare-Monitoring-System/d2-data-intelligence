# EC2 k3s Operations

Use this guide to manage the D2 data intelligence stack on the AWS EC2 k3s server.

## Cluster Basics

Run commands from your laptop through the SSH alias:

```bash
ssh ec2
```

Shared values:

```text
EC2 public IP: 52.77.254.88
Kubernetes namespace: d2
Argo CD namespace: argocd
Argo CD app: d2-data-intelligence
API deployment: d2-api
Worker deployment: d2-worker
PostgreSQL service: d2-postgres
InfluxDB service: d2-influxdb
Migration job: d2-migrate
```

On the EC2 host, use `sudo kubectl` unless you have copied the kubeconfig for your user.

## Add Developer SSH Access

Do not send anyone your `.pem` private key. The safer workflow is to create a separate Linux user for each developer and add only their public SSH key.

Ask the developer to run this on their laptop:

```bash
ssh-keygen -t ed25519 -C "developer-name"
cat ~/.ssh/id_ed25519.pub
```

They should send only the public key output. It will look like:

```text
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIxxxxxxxx developer-name
```

On the EC2 server, create their user. Replace `devjohn` with the real username:

```bash
ssh ec2

DEV_USER=devjohn
sudo adduser "$DEV_USER"
```

Grant sudo only if the developer must administer Kubernetes, services, secrets, or system packages:

```bash
sudo usermod -aG sudo "$DEV_USER"
```

Add their public SSH key:

```bash
DEV_USER=devjohn
DEV_PUBLIC_KEY='PASTE_DEVELOPER_PUBLIC_KEY_HERE'

sudo mkdir -p "/home/$DEV_USER/.ssh"
echo "$DEV_PUBLIC_KEY" | sudo tee -a "/home/$DEV_USER/.ssh/authorized_keys"
sudo chown -R "$DEV_USER:$DEV_USER" "/home/$DEV_USER/.ssh"
sudo chmod 700 "/home/$DEV_USER/.ssh"
sudo chmod 600 "/home/$DEV_USER/.ssh/authorized_keys"
```

If they need Docker access:

```bash
sudo usermod -aG docker "$DEV_USER"
```

They need to log out and log back in after being added to a group.

The developer connects with:

```bash
ssh devjohn@52.77.254.88
```

Or they can add this to their own `~/.ssh/config`:

```sshconfig
Host medicare
    HostName 52.77.254.88
    User devjohn
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes
```

Then connect with:

```bash
ssh medicare
```

## Check Status

```bash
ssh ec2 "sudo kubectl get applications -n argocd"
ssh ec2 "sudo kubectl get app d2-data-intelligence -n argocd"
ssh ec2 "sudo kubectl get pods -n d2 -o wide"
ssh ec2 "sudo kubectl get svc -n d2"
ssh ec2 "sudo kubectl get pvc -n d2"
ssh ec2 "sudo kubectl get secret -n d2"
```

The normal pod set includes:

```text
d2-api
d2-worker
d2-postgres-0
d2-influxdb-0
d2-migrate
```

## Logs

API logs:

```bash
ssh ec2 "sudo kubectl logs -n d2 deploy/d2-api -f --tail=100"
```

Worker logs:

```bash
ssh ec2 "sudo kubectl logs -n d2 deploy/d2-worker -f --tail=100"
```

PostgreSQL logs:

```bash
ssh ec2 "sudo kubectl logs -n d2 pod/d2-postgres-0 --tail=100"
```

InfluxDB logs:

```bash
ssh ec2 "sudo kubectl logs -n d2 pod/d2-influxdb-0 --tail=100"
```

Migration job logs:

```bash
ssh ec2 "sudo kubectl logs -n d2 job/d2-migrate --tail=100"
```

Describe failing pods and recent events:

```bash
ssh ec2 "sudo kubectl describe pod -n d2 -l app=d2-api"
ssh ec2 "sudo kubectl describe pod -n d2 -l app=d2-worker"
ssh ec2 "sudo kubectl get events -n d2 --sort-by=.lastTimestamp | tail -80"
```

## Restart Or Sync

Restart API and worker:

```bash
ssh ec2 "sudo kubectl rollout restart deployment/d2-api -n d2"
ssh ec2 "sudo kubectl rollout restart deployment/d2-worker -n d2"
ssh ec2 "sudo kubectl rollout status deployment/d2-api -n d2 --timeout=300s"
ssh ec2 "sudo kubectl rollout status deployment/d2-worker -n d2 --timeout=300s"
```

Ask Argo CD to refresh and reconcile D2. The app has automated sync enabled.

```bash
ssh ec2 "sudo kubectl annotate app d2-data-intelligence -n argocd argocd.argoproj.io/refresh=hard --overwrite"
ssh ec2 "sudo kubectl get app d2-data-intelligence -n argocd"
```

Rerun the migration job:

```bash
ssh ec2 "sudo kubectl delete job d2-migrate -n d2 --ignore-not-found=true"
ssh ec2 "sudo kubectl annotate app d2-data-intelligence -n argocd argocd.argoproj.io/refresh=hard --overwrite"
ssh ec2 "sudo kubectl logs -n d2 job/d2-migrate --tail=100"
```

## Health Checks

Run internal cluster checks:

```bash
ssh ec2 'sudo kubectl run d2-health-check --rm -i --restart=Never --image=curlimages/curl:8.17.0 -- sh -c "curl -fsS http://d2-api.d2.svc.cluster.local:8000/live && echo; curl -fsS http://d2-api.d2.svc.cluster.local:8000/ready && echo"'
```

Port-forward the D2 API to your laptop:

```bash
ssh -L 18000:127.0.0.1:18000 ec2 "sudo kubectl -n d2 port-forward svc/d2-api 18000:8000 --address 127.0.0.1"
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

PostgreSQL:

```bash
ssh -L 15432:127.0.0.1:15432 ec2 "sudo kubectl -n d2 port-forward svc/d2-postgres 15432:5432 --address 127.0.0.1"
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
ssh ec2 "sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.DB_USER}' | base64 -d; echo"
ssh ec2 "sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.DB_NAME}' | base64 -d; echo"
ssh ec2 "sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.DB_PASSWORD}' | base64 -d; echo"
```

InfluxDB:

```bash
ssh -L 18086:127.0.0.1:18086 ec2 "sudo kubectl -n d2 port-forward svc/d2-influxdb 18086:8086 --address 127.0.0.1"
```

Then open:

```text
http://127.0.0.1:18086
```

Read the InfluxDB credentials:

```bash
ssh ec2 "sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.INFLUX_ADMIN_USER}' | base64 -d; echo"
ssh ec2 "sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.INFLUX_ADMIN_PASSWORD}' | base64 -d; echo"
ssh ec2 "sudo kubectl -n d2 get secret d2-secrets -o jsonpath='{.data.INFLUX_TOKEN}' | base64 -d; echo"
```

InfluxDB defaults from the Kubernetes config:

```text
Org: d2
Bucket: vitals
```

## Kafka Certs And Model Files

Check that the Kafka certificate secret exists:

```bash
ssh ec2 "sudo kubectl get secret kafka-certs -n d2"
```

Check model checkpoints on the node:

```bash
ssh ec2 "sudo find /var/lib/d2/checkpoints -maxdepth 1 -type f -printf '%f %s bytes\n'"
```

## Useful Debug Commands

```bash
ssh ec2 "sudo kubectl top pods -n d2"
ssh ec2 "sudo kubectl top node"
ssh ec2 "sudo kubectl describe app d2-data-intelligence -n argocd"
ssh ec2 "sudo kubectl get deploy/d2-api -n d2 -o yaml"
```
