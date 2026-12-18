#!/usr/bin/env bash
# Feature 002 / research R17: start Leavo with the Lightsail kit (Caddy in front, internal CA for
# localhost) and run verify.sh against it. Uses its own project, network and subnet, and removes
# only what this run created.
#
#   LEAVO_IMAGE  image under test (default: leavo:ci)
#   SMOKE_ID     suffix for the project and network (default: GITHUB_RUN_ID, else this PID)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LEAVO_IMAGE="${LEAVO_IMAGE:-leavo:ci}"
export SMOKE_ID="${SMOKE_ID:-${GITHUB_RUN_ID:-$$}}"
export COMPOSE_PROJECT_NAME="leavo-kit-smoke-${SMOKE_ID}"
SUBNET="172.31.250.0/24"
NETWORK="leavo-net-smoke-${SMOKE_ID}"

# Refuse to start if the smoke subnet is already taken, rather than joining or disturbing it.
for net in $(docker network ls -q); do
  subnets="$(docker network inspect "$net" --format '{{range .IPAM.Config}}{{.Subnet}} {{end}}')"
  if grep -qw "$SUBNET" <<<"$subnets"; then
    echo "smoke: subnet $SUBNET is already used by network $(docker network inspect "$net" --format '{{.Name}}'); stopping" >&2
    exit 1
  fi
done

WORK="$(mktemp -d)"
compose() { docker compose --project-directory "$WORK" -f "$WORK/docker-compose.yml" \
  -f "$WORK/docker-compose.override.yml" -f "$WORK/smoke.override.yml" "$@"; }
cleanup() {
  status=$?
  if [[ $status -ne 0 ]]; then compose logs --no-color --tail 80 || true; fi
  compose down -v --remove-orphans >/dev/null 2>&1 || true
  rm -rf "$WORK"
  exit "$status"
}
trap cleanup EXIT

cp "$ROOT/docker-compose.yml" "$ROOT/deploy/lightsail/docker-compose.override.yml" \
  "$ROOT/deploy/lightsail/Caddyfile" "$ROOT/deploy/lightsail/verify.sh" \
  "$ROOT/scripts/ci/smoke.override.yml" "$WORK/"
cat > "$WORK/.env" <<ENV
LEAVO_IMAGE=$LEAVO_IMAGE
DB_PASSWORD=smoke-$(openssl rand -hex 12)
LEAVO_BASE_URL=https://localhost
LEAVO_SECRET_KEY=$(openssl rand -hex 32)
SMTP_URL=smtp://localhost:1025
EMAIL_FROM=Leavo <leave@smoke.test>
LEAVO_TRUSTED_PROXIES=$SUBNET
LEAVO_METRICS_TOKEN=$(openssl rand -hex 12)
LEAVO_UPDATE_CHECK=false
LEAVO_HOST=localhost
ACME_EMAIL=ops@smoke.test
ENV

echo "smoke: starting $LEAVO_IMAGE behind Caddy (project $COMPOSE_PROJECT_NAME)"
compose up -d --quiet-pull
for _ in $(seq 1 120); do
  if curl -ksf https://localhost/readyz >/dev/null 2>&1; then break; fi
  sleep 1
done

LEAVO_DIR="$WORK" bash "$WORK/verify.sh" --insecure --host localhost --ip 127.0.0.1

# Every service must sit on the smoke subnet, so LEAVO_TRUSTED_PROXIES matches Caddy.
members=$(docker network inspect "$NETWORK" \
  --format '{{range .Containers}}{{.Name}}={{.IPv4Address}} {{end}}')
for svc in leavo db caddy; do
  addr=$(tr ' ' '\n' <<<"$members" | grep -E "[-_]${svc}[-_][0-9]+=" | cut -d= -f2 || true)
  if [[ "$addr" != 172.31.250.* ]]; then
    echo "smoke: $svc is not on $NETWORK ($SUBNET): '${addr:-missing}'" >&2
    exit 1
  fi
done
echo "smoke: ok — verify.sh passed and leavo, db and caddy share $SUBNET"
