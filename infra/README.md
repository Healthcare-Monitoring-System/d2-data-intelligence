# Infrastructure (coordinate with D4 — Platform / Security / Integration)

**What to do here**

- `Dockerfile` for API and for stream worker (multi-stage builds to keep images small).
- `docker-compose.yml` for local dev: Kafka, Zookeeper or KRaft, Postgres, Keycloak (optional), D2 services.
- Kubernetes manifests or Helm chart values referencing images from your registry.
- Terraform for cloud resources if applicable.

D2 members should **not** duplicate org-wide security modules; integrate with what D4 provisions (Vault, mTLS, cluster ingress).
