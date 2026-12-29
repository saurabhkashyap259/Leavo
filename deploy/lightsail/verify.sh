#!/usr/bin/env bash
# Checks after every deploy or upgrade (contracts/network-surface.md › verify.sh).
#
#   verify.sh [--host HOST] [--ip IP] [--insecure]
#
# HOST defaults to LEAVO_HOST from .env; IP defaults to the address HOST resolves to.
# --insecure skips the certificate check and accepts any certificate (local test installs).
# Prints PASS/FAIL/SKIP per check and exits 0 only if nothing failed. Never prints .env values
# other than the host name.
set -uo pipefail

usage() { echo "usage: verify.sh [--host HOST] [--ip IP] [--insecure]" >&2; exit 2; }

HOST="" IP="" INSECURE=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --host) [[ $# -ge 2 ]] || usage; HOST="$2"; shift 2 ;;
    --ip) [[ $# -ge 2 ]] || usage; IP="$2"; shift 2 ;;
    --insecure) INSECURE=1; shift ;;
    *) usage ;;
  esac
done

cd "${LEAVO_DIR:-$(cd "$(dirname "$0")" && pwd)}" || exit 2

# Read single keys from .env without sourcing it (and without echoing anything else).
env_value() { grep -E "^$1=" .env 2>/dev/null | tail -n 1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//'; }

HOST="${HOST:-$(env_value LEAVO_HOST)}"
[[ -n "$HOST" ]] || { echo "verify: LEAVO_HOST is not set in .env and --host was not given" >&2; exit 2; }
if [[ -z "$IP" ]]; then
  IP="$(getent ahostsv4 "$HOST" 2>/dev/null | awk 'NR==1 {print $1}')"
fi
IMAGE="$(env_value LEAVO_IMAGE)"

failures=0
pass() { echo "PASS $1"; }
fail() { echo "FAIL $1: $2"; failures=$((failures + 1)); }
skip() { echo "SKIP $1: $2"; }

curl_opts=(-sS --max-time 15)
[[ -n "$INSECURE" ]] && curl_opts+=(-k)
body_file="$(mktemp)"
trap 'rm -f "$body_file"' EXIT

# 1. HTTPS readiness.
code="$(curl "${curl_opts[@]}" -o "$body_file" -w '%{http_code}' "https://$HOST/readyz" 2>/dev/null)"
body="$(cat "$body_file" 2>/dev/null)"
if [[ "$code" == 200 && "$body" == ready* ]]; then pass readyz
else fail readyz "https://$HOST/readyz returned ${code:-no answer} '${body:0:40}'"; fi

# 2. Certificate valid for HOST with more than 14 days left.
if [[ -n "$INSECURE" ]]; then
  skip certificate "--insecure"
elif echo | openssl s_client -connect "$HOST:443" -servername "$HOST" 2>/dev/null \
    | openssl x509 -noout -checkend $((14 * 86400)) -checkhost "$HOST" >/dev/null 2>&1; then
  pass certificate
else
  fail certificate "not valid for $HOST, or expires within 14 days"
fi

# 3. Plain HTTP redirects to HTTPS with 308.
result="$(curl "${curl_opts[@]}" -o /dev/null -w '%{http_code} %{redirect_url}' "http://$HOST/" 2>/dev/null)"
if [[ "$result" == "308 https://$HOST/" ]]; then pass redirect
else fail redirect "http://$HOST/ gave '${result:-no answer}', expected '308 https://$HOST/'"; fi

# 4. Readiness over plain HTTP by IP (the external health check's path).
if [[ -z "$IP" ]]; then
  fail ip-readyz "could not resolve $HOST; pass --ip"
else
  code="$(curl "${curl_opts[@]}" -o /dev/null -w '%{http_code}' "http://$IP/readyz" 2>/dev/null)"
  if [[ "$code" == 200 ]]; then pass ip-readyz
  else fail ip-readyz "http://$IP/readyz returned ${code:-no answer}"; fi
fi

# 5. Readiness over plain HTTP by host name (a health check that sends the host name). Caddy
# redirects a named host to HTTPS unless the Caddyfile gives that host its own HTTP site.
code="$(curl "${curl_opts[@]}" -o /dev/null -w '%{http_code}' "http://$HOST/readyz" 2>/dev/null)"
if [[ "$code" == 200 ]]; then pass host-readyz
else fail host-readyz "http://$HOST/readyz returned ${code:-no answer}, expected 200"; fi

# 6. Metrics are not reachable from outside.
code="$(curl "${curl_opts[@]}" -o /dev/null -w '%{http_code}' "https://$HOST/metrics" 2>/dev/null)"
if [[ "$code" == 404 ]]; then pass metrics
else fail metrics "https://$HOST/metrics returned ${code:-no answer}, expected 404"; fi

# 7. Only Caddy publishes ports, and only 80 and 443.
published="$(docker compose ps --format json 2>/dev/null | python3 -c '
import json, sys
text = sys.stdin.read().strip()
rows = json.loads(text) if text.startswith("[") else [json.loads(l) for l in text.splitlines() if l.strip()]
for row in rows:
    for p in row.get("Publishers") or []:
        if p.get("PublishedPort"):
            print("%s:%s" % (row.get("Service"), p["PublishedPort"]))
' 2>/dev/null | sort -u | tr '\n' ' ')"
unexpected="$(tr ' ' '\n' <<<"$published" | grep -v -E '^(caddy:80|caddy:443)?$' | tr '\n' ' ')"
if [[ -z "$published" ]]; then fail ports "could not read published ports from docker compose ps"
elif [[ -n "$unexpected" ]]; then fail ports "unexpected published ports: ${unexpected% }"
else pass ports; fi

# 8. The running version matches LEAVO_IMAGE's tag (exact X.Y.Z, or the X / X.Y it tracks).
running="$(docker compose exec -T leavo leavo --version 2>/dev/null | awk '{print $NF}')"
tag="${IMAGE##*:}"
[[ "$IMAGE" == *:* && "$tag" != */* ]] || tag=""
if [[ -z "$running" ]]; then
  fail version "could not read the running version"
elif [[ ! "$tag" =~ ^[0-9]+(\.[0-9]+){0,2}$ ]]; then
  skip version "running $running; image tag '${tag:-none}' isn't a version"
elif [[ "$running" == "$tag" || "$running" == "$tag".* ]]; then
  pass version
else
  fail version "running $running but LEAVO_IMAGE asks for $tag"
fi

if [[ $failures -gt 0 ]]; then
  echo "verify: $failures check(s) failed"
  exit 1
fi
echo "verify: all checks passed"
