#!/usr/bin/env bash
set -Eeuo pipefail

# Bootstrap D2 on a single AWS EC2 instance running Ubuntu.
#
# Run from the repository root:
#   sudo bash scripts/aws_m7i_k3s_argocd_bootstrap.sh
#
# Useful overrides:
#   DB_PASSWORD='strong-password' sudo -E bash scripts/aws_m7i_k3s_argocd_bootstrap.sh
#   REPO_URL='https://github.com/ORG/REPO.git' CREATE_REPO_CREDENTIAL=false sudo -E bash scripts/aws_m7i_k3s_argocd_bootstrap.sh

APP_NAME="${APP_NAME:-d2-data-intelligence}"
ARGOCD_NAMESPACE="${ARGOCD_NAMESPACE:-argocd}"
D2_NAMESPACE="${D2_NAMESPACE:-d2}"
REPO_URL="${REPO_URL:-git@github.com:Healthcare-Monitoring-System/d2-data-intelligence.git}"
TARGET_REVISION="${TARGET_REVISION:-main}"
APP_PATH="${APP_PATH:-infra/k8s/base}"
DEPLOY_KEY_PATH="${DEPLOY_KEY_PATH:-$HOME/.ssh/argocd_d2_data_intelligence}"
REPO_SECRET_NAME="${REPO_SECRET_NAME:-d2-data-intelligence-repo}"
CREATE_REPO_CREDENTIAL="${CREATE_REPO_CREDENTIAL:-auto}"
CREATE_SWAP="${CREATE_SWAP:-true}"
SWAP_SIZE="${SWAP_SIZE:-2G}"
INSTALL_ARGOCD_CLI="${INSTALL_ARGOCD_CLI:-true}"
WAIT_TIMEOUT="${WAIT_TIMEOUT:-600s}"
APP_WAIT_SECONDS="${APP_WAIT_SECONDS:-600}"
GHCR_SECRET_NAME="${GHCR_SECRET_NAME:-ghcr-pull-secret}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="${REPO_DIR:-$(cd "$SCRIPT_DIR/.." && pwd)}"
export KUBECONFIG="${KUBECONFIG:-/etc/rancher/k3s/k3s.yaml}"

log() {
  printf '\n[%s] %s\n' "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" "$*"
}

warn() {
  printf '\n[WARN] %s\n' "$*" >&2
}

die() {
  printf '\n[ERROR] %s\n' "$*" >&2
  exit 1
}

run() {
  log "+ $*"
  "$@"
}

repo_url_is_ssh() {
  [[ "$REPO_URL" == git@* || "$REPO_URL" == ssh://* ]]
}

require_root() {
  if [[ "${EUID}" -ne 0 ]]; then
    die "Run this script as root, for example: sudo bash scripts/aws_m7i_k3s_argocd_bootstrap.sh"
  fi
}

require_repo_files() {
  [[ -f "$REPO_DIR/infra/argocd/d2-application.yaml" ]] || die "Cannot find infra/argocd/d2-application.yaml under $REPO_DIR"
  [[ -f "$REPO_DIR/infra/k8s/base/kustomization.yaml" ]] || die "Cannot find infra/k8s/base/kustomization.yaml under $REPO_DIR"
}

install_base_packages() {
  log "Installing base packages"
  export DEBIAN_FRONTEND=noninteractive
  run apt-get update
  run apt-get install -y curl git jq ca-certificates openssh-client openssl
}

ensure_swap() {
  [[ "$CREATE_SWAP" == "true" ]] || {
    log "Skipping swap because CREATE_SWAP=$CREATE_SWAP"
    return
  }

  if swapon --show=NAME --noheadings | grep -q .; then
    log "Swap is already active"
    swapon --show
    return
  fi

  log "Creating $SWAP_SIZE swap file at /swapfile"
  if [[ ! -f /swapfile ]]; then
    run fallocate -l "$SWAP_SIZE" /swapfile
  fi
  run chmod 600 /swapfile
  run mkswap /swapfile
  run swapon /swapfile

  if ! grep -qE '^[[:space:]]*/swapfile[[:space:]]+' /etc/fstab; then
    run cp /etc/fstab /etc/fstab.bak
    printf '/swapfile none swap sw 0 0\n' >> /etc/fstab
  fi

  free -h
}

install_k3s() {
  if command -v k3s >/dev/null 2>&1 && systemctl is-active --quiet k3s; then
    log "k3s is already installed and running"
  else
    log "Installing k3s without Traefik"
    curl -sfL https://get.k3s.io | sh -s - --disable traefik
  fi

  [[ -f "$KUBECONFIG" ]] || die "k3s kubeconfig was not found at $KUBECONFIG"
  chmod 600 "$KUBECONFIG"
}

wait_for_kubernetes() {
  log "Waiting for Kubernetes API"
  for _ in $(seq 1 60); do
    if kubectl get nodes --request-timeout=10s >/dev/null 2>&1; then
      break
    fi
    sleep 5
  done

  run kubectl wait --for=condition=Ready nodes --all --timeout=180s
  run kubectl get nodes
}

install_argocd() {
  log "Installing Argo CD"
  kubectl create namespace "$ARGOCD_NAMESPACE" --dry-run=client -o yaml | kubectl apply -f -
  run kubectl apply -n "$ARGOCD_NAMESPACE" --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
  run kubectl wait --for=condition=Established crd/applications.argoproj.io --timeout=180s

  log "Waiting for Argo CD pods"
  kubectl wait --for=condition=Ready pods --all -n "$ARGOCD_NAMESPACE" --timeout="$WAIT_TIMEOUT" || {
    warn "Some Argo CD pods are not Ready yet; continuing so we can show status and let reconciliation proceed."
  }
  kubectl get pods -n "$ARGOCD_NAMESPACE"
}

install_argocd_cli() {
  [[ "$INSTALL_ARGOCD_CLI" == "true" ]] || return

  if command -v argocd >/dev/null 2>&1; then
    log "Argo CD CLI is already installed"
    argocd version --client || true
    return
  fi

  local arch download_arch tmp_file
  arch="$(uname -m)"
  case "$arch" in
    x86_64 | amd64) download_arch="amd64" ;;
    aarch64 | arm64) download_arch="arm64" ;;
    *) die "Unsupported CPU architecture for automatic Argo CD CLI install: $arch" ;;
  esac

  log "Installing Argo CD CLI for linux-$download_arch"
  tmp_file="$(mktemp)"
  curl -fsSL -o "$tmp_file" "https://github.com/argoproj/argo-cd/releases/latest/download/argocd-linux-${download_arch}"
  run install -m 555 "$tmp_file" /usr/local/bin/argocd
  rm -f "$tmp_file"
  argocd version --client || true
}

ensure_github_known_hosts() {
  mkdir -p "$HOME/.ssh"
  chmod 700 "$HOME/.ssh"
  touch "$HOME/.ssh/known_hosts"
  chmod 600 "$HOME/.ssh/known_hosts"

  if ! ssh-keygen -F github.com -f "$HOME/.ssh/known_hosts" >/dev/null; then
    log "Adding github.com to SSH known_hosts"
    ssh-keyscan github.com >> "$HOME/.ssh/known_hosts"
  fi
}

ensure_deploy_key() {
  repo_url_is_ssh || return

  mkdir -p "$(dirname "$DEPLOY_KEY_PATH")"
  chmod 700 "$(dirname "$DEPLOY_KEY_PATH")"

  if [[ ! -f "$DEPLOY_KEY_PATH" ]]; then
    log "Generating Argo CD deploy key at $DEPLOY_KEY_PATH"
    ssh-keygen -t ed25519 -C "argocd-aws-d2-data-intelligence" -f "$DEPLOY_KEY_PATH" -N ""
  fi

  chmod 600 "$DEPLOY_KEY_PATH"
  ensure_github_known_hosts

  if GIT_SSH_COMMAND="ssh -i $DEPLOY_KEY_PATH -o IdentitiesOnly=yes" git ls-remote "$REPO_URL" HEAD >/dev/null 2>&1; then
    log "Deploy key can read $REPO_URL"
    return
  fi

  printf '\n'
  printf 'Add this public key to GitHub as a read-only deploy key:\n\n'
  cat "${DEPLOY_KEY_PATH}.pub"
  printf '\n\nGitHub path:\n'
  printf '  Repository -> Settings -> Deploy keys -> Add deploy key\n\n'
  printf 'Leave write access disabled.\n\n'

  if [[ "${GITHUB_DEPLOY_KEY_ADDED:-false}" != "true" ]]; then
    read -r -p "After adding the deploy key in GitHub, press ENTER to continue..."
  fi

  if ! GIT_SSH_COMMAND="ssh -i $DEPLOY_KEY_PATH -o IdentitiesOnly=yes" git ls-remote "$REPO_URL" HEAD >/dev/null 2>&1; then
    die "The deploy key still cannot read $REPO_URL. Check that the .pub key was added to the correct GitHub repo."
  fi
}

configure_argocd_known_hosts() {
  repo_url_is_ssh || return

  local tmp_file sorted_file
  tmp_file="$(mktemp)"
  sorted_file="$(mktemp)"

  kubectl get configmap argocd-ssh-known-hosts-cm -n "$ARGOCD_NAMESPACE" -o jsonpath='{.data.ssh_known_hosts}' > "$tmp_file" 2>/dev/null || true
  ssh-keyscan github.com >> "$tmp_file" 2>/dev/null
  sort -u "$tmp_file" > "$sorted_file"

  kubectl create configmap argocd-ssh-known-hosts-cm -n "$ARGOCD_NAMESPACE" \
    --from-file=ssh_known_hosts="$sorted_file" \
    --dry-run=client -o yaml | kubectl apply -f -

  rm -f "$tmp_file" "$sorted_file"
}

configure_argocd_repo_credential() {
  if [[ "$CREATE_REPO_CREDENTIAL" == "false" ]]; then
    log "Skipping Argo CD repo credential because CREATE_REPO_CREDENTIAL=false"
    return
  fi

  if ! repo_url_is_ssh; then
    log "Repo URL is not SSH; skipping deploy-key repo credential"
    return
  fi

  ensure_deploy_key
  configure_argocd_known_hosts

  log "Creating Argo CD repository credential secret"
  kubectl create secret generic "$REPO_SECRET_NAME" -n "$ARGOCD_NAMESPACE" \
    --from-literal=type=git \
    --from-literal=url="$REPO_URL" \
    --from-file=sshPrivateKey="$DEPLOY_KEY_PATH" \
    --dry-run=client -o yaml | kubectl apply -f -

  run kubectl label secret "$REPO_SECRET_NAME" -n "$ARGOCD_NAMESPACE" argocd.argoproj.io/secret-type=repository --overwrite
}

create_d2_secret() {
  log "Creating D2 namespace and runtime secret"
  kubectl create namespace "$D2_NAMESPACE" --dry-run=client -o yaml | kubectl apply -f -

  if kubectl get secret d2-secrets -n "$D2_NAMESPACE" >/dev/null 2>&1 && [[ "${UPDATE_D2_SECRET:-false}" != "true" ]]; then
    log "Secret d2-secrets already exists; leaving it unchanged. Set UPDATE_D2_SECRET=true to replace it."
    return
  fi

  local db_user db_name db_password database_url influx_admin_user influx_admin_password influx_token
  db_user="${DB_USER:-d2}"
  db_name="${DB_NAME:-d2_vitals}"
  db_password="${DB_PASSWORD:-}"
  influx_admin_user="${INFLUX_ADMIN_USER:-admin}"
  influx_admin_password="${INFLUX_ADMIN_PASSWORD:-}"
  influx_token="${INFLUX_TOKEN:-}"

  if [[ -z "$db_password" ]]; then
    db_password="$(openssl rand -hex 16)"
    log "Generated a random database password for the Kubernetes secret"
  fi

  if [[ -z "$influx_admin_password" ]]; then
    influx_admin_password="$(openssl rand -hex 16)"
    log "Generated a random InfluxDB admin password for the Kubernetes secret"
  fi

  if [[ -z "$influx_token" ]]; then
    influx_token="$(openssl rand -hex 32)"
    log "Generated a random InfluxDB token for the Kubernetes secret"
  fi

  database_url="${DATABASE_URL:-postgresql+asyncpg://${db_user}:${db_password}@d2-postgres:5432/${db_name}}"

  kubectl create secret generic d2-secrets -n "$D2_NAMESPACE" \
    --from-literal=DB_USER="$db_user" \
    --from-literal=DB_PASSWORD="$db_password" \
    --from-literal=DB_NAME="$db_name" \
    --from-literal=DATABASE_URL="$database_url" \
    --from-literal=INFLUX_ADMIN_USER="$influx_admin_user" \
    --from-literal=INFLUX_ADMIN_PASSWORD="$influx_admin_password" \
    --from-literal=INFLUX_TOKEN="$influx_token" \
    --dry-run=client -o yaml | kubectl apply -f -
}

create_ghcr_pull_secret_if_configured() {
  if [[ -z "${GHCR_USERNAME:-}" || -z "${GHCR_TOKEN:-}" ]]; then
    log "No GHCR_USERNAME/GHCR_TOKEN provided; assuming the GHCR image is public or already accessible"
    return
  fi

  log "Creating GHCR image pull secret"
  kubectl create secret docker-registry "$GHCR_SECRET_NAME" -n "$D2_NAMESPACE" \
    --docker-server=ghcr.io \
    --docker-username="$GHCR_USERNAME" \
    --docker-password="$GHCR_TOKEN" \
    --dry-run=client -o yaml | kubectl apply -f -

  kubectl patch serviceaccount default -n "$D2_NAMESPACE" \
    -p "{\"imagePullSecrets\":[{\"name\":\"${GHCR_SECRET_NAME}\"}]}" >/dev/null
}

apply_argocd_application() {
  local app_file patch_json
  app_file="$REPO_DIR/infra/argocd/d2-application.yaml"

  log "Applying Argo CD Application"
  run kubectl apply --validate=false --request-timeout=60s -f "$app_file"

  patch_json="$(jq -n \
    --arg repo "$REPO_URL" \
    --arg revision "$TARGET_REVISION" \
    --arg path "$APP_PATH" \
    '{"spec":{"source":{"repoURL":$repo,"targetRevision":$revision,"path":$path}}}')"

  run kubectl patch application "$APP_NAME" -n "$ARGOCD_NAMESPACE" --type merge -p "$patch_json"
  kubectl annotate application "$APP_NAME" -n "$ARGOCD_NAMESPACE" argocd.argoproj.io/refresh=hard --overwrite >/dev/null
}

wait_for_application() {
  log "Waiting for Argo CD to compare and sync $APP_NAME"

  local start sync_status health_status message
  start="$SECONDS"

  while (( SECONDS - start < APP_WAIT_SECONDS )); do
    sync_status="$(kubectl get application "$APP_NAME" -n "$ARGOCD_NAMESPACE" -o jsonpath='{.status.sync.status}' 2>/dev/null || true)"
    health_status="$(kubectl get application "$APP_NAME" -n "$ARGOCD_NAMESPACE" -o jsonpath='{.status.health.status}' 2>/dev/null || true)"
    message="$(kubectl get application "$APP_NAME" -n "$ARGOCD_NAMESPACE" -o jsonpath='{range .status.conditions[*]}{.type}{": "}{.message}{"; "}{end}' 2>/dev/null || true)"

    printf '[%s] sync=%s health=%s %s\n' "$(date -u '+%H:%M:%S')" "${sync_status:-unknown}" "${health_status:-unknown}" "$message"

    if [[ "$sync_status" == "Synced" ]]; then
      return 0
    fi

    sleep 15
  done

  warn "Timed out waiting for Argo CD to reach Synced. Printing current Application details."
  kubectl describe application "$APP_NAME" -n "$ARGOCD_NAMESPACE" || true
  return 1
}

print_status() {
  log "Final status"
  kubectl get applications -n "$ARGOCD_NAMESPACE" || true
  kubectl get all -n "$D2_NAMESPACE" || true
  kubectl get pvc -n "$D2_NAMESPACE" || true

  printf '\nUseful follow-up commands:\n'
  printf '  kubectl get pods -n %s --request-timeout=20s\n' "$D2_NAMESPACE"
  printf '  kubectl logs -n %s deploy/d2-api --tail=100 --request-timeout=20s\n' "$D2_NAMESPACE"
  printf '  kubectl logs -n %s job/d2-migrate --tail=100 --request-timeout=20s\n' "$D2_NAMESPACE"
  printf '  kubectl port-forward svc/d2-api -n %s 8000:8000 --address 127.0.0.1\n' "$D2_NAMESPACE"
}

main() {
  require_root
  require_repo_files

  log "Bootstrapping D2 on AWS EC2 with k3s and Argo CD"
  log "Repository directory: $REPO_DIR"
  log "Application repo URL: $REPO_URL"

  install_base_packages
  ensure_swap
  install_k3s
  wait_for_kubernetes
  install_argocd
  install_argocd_cli
  configure_argocd_repo_credential
  create_d2_secret
  create_ghcr_pull_secret_if_configured
  apply_argocd_application
  wait_for_application || true
  print_status

  log "Bootstrap complete"
}

main "$@"
