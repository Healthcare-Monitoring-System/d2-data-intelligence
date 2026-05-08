#!/usr/bin/env bash
set -Eeuo pipefail

# Compact access helper for the D2 Kubernetes server.
#
# Defaults to the current Droplet:
#   ssh root@139.59.66.194
#
# Examples:
#   scripts/d2_server_access.sh status
#   scripts/d2_server_access.sh api
#   scripts/d2_server_access.sh postgres-shell
#   scripts/d2_server_access.sh postgres-forward
#   scripts/d2_server_access.sh postgres-creds
#   scripts/d2_server_access.sh influx-forward
#   scripts/d2_server_access.sh influx-creds

SERVER="${SERVER:-139.59.66.194}"
SSH_USER="${SSH_USER:-root}"
SSH_TARGET="${SSH_TARGET:-${SSH_USER}@${SERVER}}"
NAMESPACE="${NAMESPACE:-d2}"
API_LOCAL_PORT="${API_LOCAL_PORT:-18000}"
POSTGRES_LOCAL_PORT="${POSTGRES_LOCAL_PORT:-15432}"
INFLUX_LOCAL_PORT="${INFLUX_LOCAL_PORT:-18086}"

usage() {
  cat <<EOF
Usage:
  $0 status
  $0 ssh
  $0 api
  $0 postgres-shell
  $0 postgres-forward
  $0 postgres-creds
  $0 influx-forward
  $0 influx-creds

Defaults:
  SSH target: ${SSH_TARGET}
  Namespace:  ${NAMESPACE}

Environment overrides:
  SERVER=139.59.66.194
  SSH_USER=root
  SSH_TARGET=root@139.59.66.194
  API_LOCAL_PORT=18000
  POSTGRES_LOCAL_PORT=15432
  INFLUX_LOCAL_PORT=18086

Notes:
  - Keep forward commands running while using the local port.
  - Postgres local GUI target after postgres-forward:
      host=127.0.0.1 port=${POSTGRES_LOCAL_PORT}
  - API after api:
      http://127.0.0.1:${API_LOCAL_PORT}/ready
EOF
}

remote() {
  ssh "$SSH_TARGET" "$@"
}

case "${1:-}" in
  status)
    remote "kubectl get applications -n argocd; kubectl get pods -n ${NAMESPACE}; kubectl get svc -n ${NAMESPACE}; kubectl get pvc -n ${NAMESPACE}"
    ;;

  ssh)
    ssh "$SSH_TARGET"
    ;;

  api)
    echo "Opening API tunnel: http://127.0.0.1:${API_LOCAL_PORT}"
    echo "Try: curl http://127.0.0.1:${API_LOCAL_PORT}/ready"
    ssh -L "${API_LOCAL_PORT}:127.0.0.1:8000" "$SSH_TARGET" \
      "kubectl port-forward -n ${NAMESPACE} svc/d2-api 8000:8000 --address 127.0.0.1"
    ;;

  postgres-shell)
    remote "DB_USER=\$(kubectl get secret d2-secrets -n ${NAMESPACE} -o jsonpath='{.data.DB_USER}' | base64 -d); DB_NAME=\$(kubectl get secret d2-secrets -n ${NAMESPACE} -o jsonpath='{.data.DB_NAME}' | base64 -d); kubectl exec -it -n ${NAMESPACE} d2-postgres-0 -- psql -U \"\$DB_USER\" -d \"\$DB_NAME\""
    ;;

  postgres-forward)
    echo "Opening Postgres tunnel on local port ${POSTGRES_LOCAL_PORT}"
    echo "Use a SQL client with host=127.0.0.1 port=${POSTGRES_LOCAL_PORT}"
    echo "Run '$0 postgres-creds' in another terminal for credentials."
    ssh -L "${POSTGRES_LOCAL_PORT}:127.0.0.1:5432" "$SSH_TARGET" \
      "kubectl port-forward -n ${NAMESPACE} svc/d2-postgres 5432:5432 --address 127.0.0.1"
    ;;

  postgres-creds)
    remote "printf 'DB_USER='; kubectl get secret d2-secrets -n ${NAMESPACE} -o jsonpath='{.data.DB_USER}' | base64 -d; printf '\nDB_PASSWORD='; kubectl get secret d2-secrets -n ${NAMESPACE} -o jsonpath='{.data.DB_PASSWORD}' | base64 -d; printf '\nDB_NAME='; kubectl get secret d2-secrets -n ${NAMESPACE} -o jsonpath='{.data.DB_NAME}' | base64 -d; printf '\nHOST=127.0.0.1\nPORT=${POSTGRES_LOCAL_PORT}\n'"
    ;;

  influx-forward)
    echo "Opening InfluxDB tunnel on local port ${INFLUX_LOCAL_PORT}"
    echo "Use: http://127.0.0.1:${INFLUX_LOCAL_PORT}"
    echo "Run '$0 influx-creds' in another terminal for credentials."
    ssh -L "${INFLUX_LOCAL_PORT}:127.0.0.1:8086" "$SSH_TARGET" \
      "kubectl get svc -n ${NAMESPACE} d2-influxdb >/dev/null && kubectl port-forward -n ${NAMESPACE} svc/d2-influxdb 8086:8086 --address 127.0.0.1"
    ;;

  influx-creds)
    remote "printf 'INFLUX_URL=http://127.0.0.1:${INFLUX_LOCAL_PORT}\nINFLUX_ORG='; kubectl get configmap d2-config -n ${NAMESPACE} -o jsonpath='{.data.INFLUX_ORG}'; printf '\nINFLUX_BUCKET='; kubectl get configmap d2-config -n ${NAMESPACE} -o jsonpath='{.data.INFLUX_BUCKET}'; printf '\nINFLUX_ADMIN_USER='; kubectl get secret d2-secrets -n ${NAMESPACE} -o jsonpath='{.data.INFLUX_ADMIN_USER}' | base64 -d; printf '\nINFLUX_ADMIN_PASSWORD='; kubectl get secret d2-secrets -n ${NAMESPACE} -o jsonpath='{.data.INFLUX_ADMIN_PASSWORD}' | base64 -d; printf '\nINFLUX_TOKEN='; kubectl get secret d2-secrets -n ${NAMESPACE} -o jsonpath='{.data.INFLUX_TOKEN}' | base64 -d; printf '\n'"
    ;;

  "" | -h | --help | help)
    usage
    ;;

  *)
    echo "Unknown command: $1" >&2
    usage >&2
    exit 2
    ;;
esac
