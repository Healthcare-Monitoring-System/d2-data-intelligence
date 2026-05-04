# Kubernetes and Argo CD Guide

This guide explains what Kubernetes and Argo CD are, how they replace the current Docker Compose server workflow, and how to start implementing them for D2.

## What Kubernetes Is

Kubernetes is a server/container manager.

With Docker Compose, you say:

```text
Run these containers together on this one server.
```

With Kubernetes, you say:

```text
This is the desired state of my system. Keep it running.
```

Kubernetes then handles starting containers, restarting failed containers, exposing services, storing secrets, and scaling replicas.

Common Kubernetes objects:

- `Pod`: one running container group.
- `Deployment`: keeps API or worker pods running.
- `Service`: stable internal network name for pods.
- `Job`: one-time task, useful for database migrations.
- `Secret`: passwords and tokens.
- `ConfigMap`: non-secret environment values.
- `PersistentVolumeClaim`: disk storage for stateful containers like Postgres.
- `Namespace`: logical folder inside the cluster.

## What Argo CD Is

Argo CD is a GitOps deploy tool for Kubernetes.

Without Argo CD:

```text
Developer SSHs into server
Runs commands manually
Maybe forgets a step
```

With Argo CD:

```text
Developer pushes Kubernetes YAML to Git
Argo CD watches Git
Argo CD applies the YAML to Kubernetes
```

Git becomes the source of truth. If someone changes the cluster manually, Argo CD can show that the cluster drifted from Git.

Official docs describe Argo CD as declarative GitOps continuous delivery for Kubernetes. The official getting started flow installs Argo CD into an `argocd` namespace and then creates an Application that points at a Git repo path.

## How This Maps To D2

Current Docker Compose services:

| Compose service | Kubernetes equivalent |
| --- | --- |
| `api` | `Deployment` + `Service` |
| `worker` | `Deployment` |
| `migrate` | `Job` |
| `postgres` | `StatefulSet` + `Service` + `PersistentVolumeClaim` |
| `influxdb` | `StatefulSet` later, or managed service |
| `kafka` / `zookeeper` | External managed Kafka recommended |

For learning/demo, this repo includes a simple Kubernetes Postgres manifest. For production, prefer managed Postgres and managed Kafka.

## Implementation Plan

1. Build and push a Docker image to a registry.
2. Create or install a Kubernetes cluster.
3. Install Argo CD into the cluster.
4. Put Kubernetes manifests in Git under `infra/k8s/base`.
5. Put the Argo CD Application manifest in Git under `infra/argocd`.
6. Argo CD syncs the app from Git into the cluster.

For a command-by-command Droplet setup, follow **[DROPLET_K3S_ARGOCD_RUNBOOK.md](DROPLET_K3S_ARGOCD_RUNBOOK.md)**.

## Option A: Single VPS With k3s

This is the simplest way to learn Kubernetes on your current server.

Install k3s:

```bash
curl -sfL https://get.k3s.io | sh -
```

Use `kubectl`:

```bash
kubectl get nodes
kubectl get pods -A
```

If you are root on the server, k3s usually writes kubeconfig here:

```bash
/etc/rancher/k3s/k3s.yaml
```

This option is cheap and good for learning. It is not the same as a managed production cluster.

## Option B: Managed Kubernetes

Use this when the team needs a more realistic platform:

- AWS: EKS
- DigitalOcean: DOKS
- Azure: AKS
- Google Cloud: GKE

Managed Kubernetes is easier to operate but usually costs more than a free VPS.

## Build And Push The Image

Kubernetes needs an image in a registry. It cannot use your local Docker build unless the cluster node has that image.

Example with Docker Hub:

```bash
docker build -t DOCKERHUB_USERNAME/d2-data-intelligence:0.1.0 .
docker push DOCKERHUB_USERNAME/d2-data-intelligence:0.1.0
```

Then edit `infra/k8s/base/api-deployment.yaml`, `worker-deployment.yaml`, and `migrate-job.yaml` and replace:

```text
ghcr.io/your-org/d2-data-intelligence:latest
```

with your real image.

## Install Argo CD

Official Argo CD install pattern:

```bash
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
```

Check it:

```bash
kubectl get pods -n argocd
```

Access the UI from your laptop or server:

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443
```

Get the initial admin password:

```bash
kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d; echo
```

Login at:

```text
https://localhost:8080
```

Username:

```text
admin
```

Change the admin password after first login.

## Deploy D2 With Argo CD

Edit `infra/argocd/d2-application.yaml`:

```yaml
repoURL: https://github.com/YOUR_ORG/YOUR_REPO.git
targetRevision: main
path: infra/k8s/base
```

Apply it:

```bash
kubectl apply -f infra/argocd/d2-application.yaml
```

Watch Argo CD create the app:

```bash
kubectl get applications -n argocd
kubectl get pods -n d2
```

## Check The App

Check Kubernetes resources:

```bash
kubectl get all -n d2
kubectl get pvc -n d2
```

Check API logs:

```bash
kubectl logs -n d2 deploy/d2-api --tail=100
```

Check worker logs:

```bash
kubectl logs -n d2 deploy/d2-worker --tail=100
```

Port-forward the API:

```bash
kubectl port-forward -n d2 svc/d2-api 8000:8000
```

Then test:

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/ready
```

## Team Workflow With Argo CD

New workflow:

```text
Developer changes code
Developer pushes branch
Team reviews PR
PR merges into main
CI builds and pushes Docker image
Manifest image tag is updated in Git
Argo CD syncs Kubernetes to match Git
```

The server should no longer be updated with `docker compose up -d --build`. Kubernetes and Argo CD handle running the app.

## Important Notes

- Do not commit real `Secret` values. Use the example secret file as a template.
- Local Postgres inside Kubernetes is okay for a demo, but managed Postgres is better for production.
- Kafka/Zookeeper are intentionally not included in the starter Kubernetes manifests. Use external Kafka for production.
- Argo CD needs Git access. For private repos, configure repository credentials in Argo CD.
- Start simple: deploy API + Postgres first, then worker, then external Kafka, then ingress/HTTPS.

## Useful Official Docs

- Kubernetes concepts: https://kubernetes.io/docs/concepts/
- Argo CD getting started: https://argo-cd.readthedocs.io/en/release-3.4/getting_started/
- AWS EKS and Argo CD: https://docs.aws.amazon.com/eks/latest/userguide/argocd.html
