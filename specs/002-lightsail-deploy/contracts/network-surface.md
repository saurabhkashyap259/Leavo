# Contract: Network surface of `leavo-prod`

**Requirements**: FR-009, FR-010, FR-024, SC-007 · **Research**: R8 to R10

## Lightsail instance firewall (IPv4 and IPv6)

| Port | Protocol | Source | Purpose |
|------|----------|--------|---------|
| 80 | TCP | any | HTTP: ACME challenge, `/readyz` for the health check, redirect to HTTPS |
| 443 | TCP | any | HTTPS: Leavo |
| 22 | TCP | **Lightsail browser SSH only** (the "Restrict to Lightsail browser SSH" option) | admin access through the AWS console, with IAM and MFA. This is what FR-010 means by "closed to the internet". |
| 22 | TCP | one `/32` address, **temporary** | emergency key only (FR-010b): added for one session, removed afterwards, recorded in the runbook |

Every other port is closed. From an outside scan, only **80 and 443** may show as open; 22 shows as **filtered** (SC-007).

## Published container ports (on the host)

| Service | Published | Note |
|---------|-----------|------|
| caddy | `80:80`, `443:443` | the only published ports |
| leavo | **none** | `ports: !reset []` in the override; reached only as `leavo:8080` on the Compose network |
| db | **none** | Compose network only |

Compose network: the **`default`** network, given the fixed name `leavo-net` (bridge), with subnet `172.30.0.0/24`. The override pins it and declares no other network, so `caddy`, `leavo` and `db` all join it. `LEAVO_TRUSTED_PROXIES` equals this subnet, so Leavo trusts the `X-Forwarded-For` header only from Caddy.

## Routes through Caddy

| Request | Response |
|---------|----------|
| `https://$LEAVO_HOST/*` | proxied to `leavo:8080`; responses compressed with zstd or gzip |
| `https://$LEAVO_HOST/metrics` | **404** from Caddy; never proxied |
| `http://$LEAVO_HOST/readyz` and `http://<static-ip>/readyz` | proxied to `leavo:8080/readyz`: **200 `ready`** or **503 `not ready`**. The body never carries a version, data or error detail; this public exposure is accepted (spec Assumptions). |
| `http://$LEAVO_HOST/*` (any other path) | **308** to `https://$LEAVO_HOST{uri}` |
| `http://<static-ip>/*` (any other path) | **308** to `https://$LEAVO_HOST{uri}` |
| ACME HTTP-01 challenge | handled by Caddy |

TLS: certificates from Let's Encrypt, issued and renewed automatically, stored in the `caddy-data` volume.

**Logging**: Caddy has no `log` directive, so there's no access log (FR-012a). Container logs are capped at 10 MB × 5 per service, readable only by root.

## Outbound connections from the instance

| Destination | Port | Why |
|-------------|------|-----|
| `email-smtp.ap-southeast-1.amazonaws.com` | 465 | SES SMTP |
| `smtp-relay.gmail.com` | 587 | fallback sender (FR-014b), only when switched on |
| `ghcr.io`, Docker Hub | 443 | pulling images |
| `s3.ap-southeast-1.amazonaws.com`, `email.ap-southeast-1.amazonaws.com` | 443 | backup upload and failure email |
| `api.github.com` | 443 | daily update check (`LEAVO_UPDATE_CHECK=true`) |
| Ubuntu and Docker apt mirrors | 80, 443 | security updates |
| Let's Encrypt ACME | 443 | certificates |

## `verify.sh`: checks after a deploy or upgrade

Usage: `verify.sh [--host HOST] [--ip IP] [--insecure]`. HOST and IP default to `LEAVO_HOST` from `.env` and the instance's public IP.

Exit code 0 only if **every** check passes. Each check prints `PASS <name>` or `FAIL <name>: <reason>`.

| # | Check | Passes when |
|---|-------|-------------|
| 1 | `https://HOST/readyz` | 200 with body `ready` |
| 2 | Certificate | valid for HOST, with more than 14 days left (skipped with `--insecure`) |
| 3 | `http://HOST/` | 308 with `Location: https://HOST/` |
| 4 | `http://IP/readyz` | 200 (the health-check path) |
| 5 | `http://HOST/readyz` | 200, not a redirect (a health check that sends the host name) |
| 6 | `https://HOST/metrics` | 404 |
| 7 | Ports | `docker compose ps --format json` shows no published port other than caddy's 80 and 443 |
| 8 | Version | `docker compose exec leavo leavo --version`, or the image tag, matches `LEAVO_IMAGE` |

The outside port scan (`nmap -Pn -p- <static-ip>` from a laptop) is a manual step in `quickstart.md`.
