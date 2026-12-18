#!/usr/bin/env bash
# Nightly off-server copy of Leavo (contracts/server-env.md › backup.sh).
#
#   backup.sh [--label LABEL] [--dry-run]
#
# Dumps the database (pg_dump -Fc) and archives the uploads, uploads both to
# s3://$BACKUP_BUCKET/$BACKUP_PREFIX/YYYY/MM/DD/ named with the date (UTC) and the running Leavo
# version, then publishes the BackupSucceeded metric. On failure it emails ALERT_TO.
#
# Exit codes: 0 ok · 2 usage/configuration/already running · 3 version or dump failed ·
#             4 archive failed · 5 upload failed
#
# Reads backup.env from the install directory (default: this script's directory). The aws CLI
# runs in a container; credentials are passed by name (-e VAR), never on the command line.
set -uo pipefail

# renovate: datasource=docker depName=amazon/aws-cli
AWS_CLI_IMAGE="${AWS_CLI_IMAGE:-amazon/aws-cli:2.44.3}"
PINNED_AWS_CLI_IMAGE="$AWS_CLI_IMAGE"

usage() { echo "usage: backup.sh [--label LABEL] [--dry-run]" >&2; exit 2; }

LABEL="" DRY_RUN=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --label)
      [[ $# -ge 2 ]] || usage
      [[ "$2" =~ ^[a-z0-9-]{1,32}$ ]] || { echo "backup: --label must match [a-z0-9-]{1,32}" >&2; exit 2; }
      LABEL="$2"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    *) usage ;;
  esac
done

cd "${LEAVO_DIR:-$(cd "$(dirname "$0")" && pwd)}" || exit 2

[[ -r backup.env ]] || { echo "backup: backup.env not found in $PWD" >&2; exit 2; }
set -a
# shellcheck disable=SC1091
. ./backup.env
set +a
METRIC_NAMESPACE="${METRIC_NAMESPACE:-Leavo/Backup}"
AWS_CLI_IMAGE="${AWS_CLI_IMAGE:-$PINNED_AWS_CLI_IMAGE}"
for key in BACKUP_BUCKET BACKUP_PREFIX AWS_REGION AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY ALERT_FROM ALERT_TO; do
  [[ -n "${!key:-}" ]] || { echo "backup: $key is not set in backup.env" >&2; exit 2; }
done

# One run at a time.
exec 9>"${BACKUP_LOCK_FILE:-/run/leavo-backup.lock}" || exit 2
flock -n 9 || { echo "backup: another backup is already running" >&2; exit 2; }

WORK="$(mktemp -d)"
LOG="$WORK/backup.log"
trap 'rm -rf "$WORK"' EXIT

log() { echo "backup: $*" | tee -a "$LOG"; }

aws() {
  docker run --rm -e AWS_ACCESS_KEY_ID -e AWS_SECRET_ACCESS_KEY -e AWS_REGION \
    -v "$WORK:/backup:ro" "$AWS_CLI_IMAGE" "$@"
}

alert() {
  local step="$1" subject body
  subject="Leavo backup FAILED on $(hostname) ($step)"
  # Last lines of this run's log, with anything that looks like a credential removed.
  body="$(tail -n 20 "$LOG" 2>/dev/null \
    | sed -E -e 's/(AKIA|ASIA)[A-Z0-9]{12,}/[redacted]/g' -e 's#://[^/@ ]+@#://[redacted]@#g')"
  local to=()
  IFS=',' read -r -a to <<<"$ALERT_TO"
  if ! aws ses send-email --from "$ALERT_FROM" --to "${to[@]}" \
      --subject "$subject" --text "${body:-no log}" >/dev/null 2>&1; then
    log "could not send the failure email"
  fi
}

die() {
  local code="$1" step="$2"; shift 2
  log "FAILED at $step: $*"
  alert "$step"
  exit "$code"
}

size() { wc -c <"$1" | tr -d ' '; }

STAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
DAY="${STAMP:0:10}"
DIR="${DAY//-//}"

VERSION="$(docker compose exec -T leavo leavo --version 2>>"$LOG" | awk '{print $NF}')"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+ ]] || die 3 version "could not read the running Leavo version"
log "version ok $VERSION"

SUFFIX="$DAY${LABEL:+-$LABEL}-v$VERSION"
DUMP="leavo-db-$SUFFIX.dump"
UPLOADS="leavo-uploads-$SUFFIX.tgz"
DEST="s3://$BACKUP_BUCKET/$BACKUP_PREFIX/$DIR"

if [[ -n "$DRY_RUN" ]]; then
  log "dry run: would dump the database to $DEST/$DUMP"
  log "dry run: would archive the uploads to $DEST/$UPLOADS"
  log "dry run: would publish $METRIC_NAMESPACE BackupSucceeded=1 with $AWS_CLI_IMAGE"
  exit 0
fi

docker compose exec -T db pg_dump -U leavo -Fc leavo >"$WORK/$DUMP" 2>>"$LOG" \
  && [[ -s "$WORK/$DUMP" ]] || die 3 dump "pg_dump failed"
log "dump ok $(size "$WORK/$DUMP") bytes"

app="$(docker compose ps -q leavo 2>>"$LOG")"
db="$(docker compose ps -q db 2>>"$LOG")"
db_image="$(docker inspect -f '{{.Config.Image}}' "$db" 2>>"$LOG")"
[[ -n "$app" && -n "$db_image" ]] || die 4 archive "leavo or db container not found"
# Read-only view of the app's uploads volume, archived with tar from the (already pulled)
# PostgreSQL image, so no extra image is needed.
docker run --rm --volumes-from "$app:ro" --entrypoint tar "$db_image" \
  czf - -C /data/uploads . >"$WORK/$UPLOADS" 2>>"$LOG" \
  && [[ -s "$WORK/$UPLOADS" ]] || die 4 archive "archiving the uploads failed"
log "archive ok $(size "$WORK/$UPLOADS") bytes"

for file in "$DUMP" "$UPLOADS"; do
  aws s3 cp "/backup/$file" "$DEST/$file" --sse AES256 --only-show-errors >>"$LOG" 2>&1 \
    || die 5 upload "uploading $file failed"
  log "upload ok $DEST/$file"
done

if aws cloudwatch put-metric-data --namespace "$METRIC_NAMESPACE" \
    --metric-name BackupSucceeded --value 1 --unit Count >>"$LOG" 2>&1; then
  log "metric ok"
else
  log "warning: could not publish the BackupSucceeded metric (the missing-copy alarm will notice repeats)"
fi
log "done"
