# Lightsail deploy kit

Files for running Leavo on one small Linux server (built for AWS Lightsail, but nothing here is
Lightsail-only) with automatic HTTPS, private metrics, and nightly copies to S3.

The full guide is [Install on AWS Lightsail](../../docs/book/src/install/lightsail.md).

| File | What it does |
|------|--------------|
| `docker-compose.override.yml` | Adds Caddy on ports 80 and 443, stops publishing Leavo's port 8080, and puts every service on one network (`leavo-net`, `172.30.0.0/24`) |
| `Caddyfile` | HTTPS for `LEAVO_HOST`; `/metrics` returns 404; plain HTTP serves only `/readyz` and redirects everything else; no access log |
| `verify.sh` | Seven checks to run after every deploy or upgrade |
| `backup.sh` | Database dump and uploads archive to S3, named with the date and Leavo version; a success metric; a failure email |
| `leavo-backup.service`, `leavo-backup.timer` | Run `backup.sh` every night at 17:30 UTC |
| `iam-backup-policy.json` | The backup user's policy: write backups, send the failure email, publish the metric, nothing else |
| `backup.env.example` | The settings `backup.sh` reads |

## Layout on the server

```text
/opt/leavo/
├── docker-compose.yml            # from the release
├── .env                          # from the release's .env.example, plus the keys below (mode 600)
├── docker-compose.override.yml   # this kit
├── Caddyfile                     # this kit
├── verify.sh, backup.sh          # this kit (executable)
└── backup.env                    # from backup.env.example (mode 600)
```

Add these to `.env` as well as Leavo's usual settings:

```bash
LEAVO_HOST=leave.example.com          # the address people open; read by Caddy and verify.sh
ACME_EMAIL=ops@example.com            # Let's Encrypt expiry notices
LEAVO_BASE_URL=https://leave.example.com
LEAVO_TRUSTED_PROXIES=172.30.0.0/24   # must equal the network subnet in the override
LEAVO_METRICS_TOKEN=<openssl rand -hex 24>
```

`LEAVO_TRUSTED_PROXIES` lets Leavo see real client addresses behind Caddy, so sign-in rate
limits work per person. If you change the subnet in the override, change it here too.

## Every deploy

```bash
cd /opt/leavo
docker compose up -d
./verify.sh
```
