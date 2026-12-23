# Contract: Server configuration files

**Requirements**: FR-008, FR-011, FR-013, FR-014b, FR-019 to FR-021 · **Research**: R9 to R13

The examples use the confirmed values (`leavo.aktivolabs.com`, ap-southeast-1) and placeholders such as `<…>` for secrets. Real values exist only on the server and in the company password manager.

## `/opt/leavo/.env`: root, mode 600

Read by Docker Compose, Leavo and Caddy. **No new Leavo variables are introduced**: every Leavo key already exists in [operate/configuration.md](../../../docs/book/src/operate/configuration.md).

| Key | Example | Required | Notes |
|-----|---------|----------|-------|
| `LEAVO_IMAGE` | `ghcr.io/aktivolabs/leavo:0` | yes | Pinned to the major version for normal running; set an exact `X.Y.Z` to roll back |
| `DB_PASSWORD` | `<openssl rand -hex 24>` | yes | Used by Compose for the `db` service and `DATABASE_URL` |
| `LEAVO_BASE_URL` | `https://leavo.aktivolabs.com` | yes | Used in email links |
| `LEAVO_SECRET_KEY` | `<openssl rand -hex 32>` | yes | Changing it signs everyone out |
| `SMTP_URL` | `smtps://<access-key-id>:<derived-smtp-pass>@email-smtp.ap-southeast-1.amazonaws.com:465` | yes | Fallback: `smtp://smtp-relay.gmail.com:587?tls=required` |
| `EMAIL_FROM` | `Leavo <team mailbox>` | yes | The existing team mailbox at aktivolabs.com; it receives bounces and replies. The address is in the vault |
| `LEAVO_TRUSTED_PROXIES` | `172.30.0.0/24` | yes | Must equal the override's network subnet |
| `LEAVO_METRICS_TOKEN` | `<openssl rand -hex 24>` | yes | `/metrics` is also blocked at Caddy |
| `LEAVO_UPDATE_CHECK` | `true` | no | Default `true`; checks upstream releases daily |
| `LOG_LEVEL` | `info` | no | |
| `LEAVO_HOST` | `leavo.aktivolabs.com` | yes (kit) | Read by Caddy and `verify.sh`, not by Leavo |
| `ACME_EMAIL` | `<operator email>` | yes (kit) | Let's Encrypt expiry notices; read by Caddy |

**Validation at start-up**: Leavo refuses to start with a missing or invalid required key (existing behaviour). Caddy refuses to start if `LEAVO_HOST` is empty.

## `/opt/leavo/backup.env`: root, mode 600

Read only by `backup.sh`.

| Key | Example | Notes |
|-----|---------|-------|
| `BACKUP_BUCKET` | `aktivolabs-leavo-backups` | |
| `BACKUP_PREFIX` | `leavo` | Object keys `<prefix>/YYYY/MM/DD/…` |
| `AWS_REGION` | `ap-southeast-1` | |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | `<server access key>` | Second key of the operator's IAM user (not write-only; spec FR-020); rotated yearly |
| `ALERT_FROM` | `<team mailbox>` | The same address as `EMAIL_FROM`; with the kit's write-only user it must match the `ses:FromAddress` condition |
| `ALERT_TO` | `<operator email>[,<second email>]` | Backup-failure recipients |
| `AWS_CLI_IMAGE` | *(optional)* | Overrides the pinned default in `backup.sh`, which Renovate keeps current (R13). Leave unset normally. |
| `METRIC_NAMESPACE` | `Leavo/Backup` | With the kit's write-only user, must match the `cloudwatch:namespace` condition |

## `backup.sh`: command-line contract

```
backup.sh [--label LABEL] [--dry-run]
```

| Item | Contract |
|------|----------|
| Working directory | `/opt/leavo`. It reads `.env` for `DB_PASSWORD` (not echoed) and `backup.env`. |
| Steps | 1. Read the running version: `docker compose exec -T leavo leavo --version` → `X.Y.Z`. 2. `pg_dump -Fc` from the `db` service into a temporary directory. 3. tar the `uploads` volume. 4. upload both to `s3://$BACKUP_BUCKET/$BACKUP_PREFIX/YYYY/MM/DD/`. 5. on success, `aws cloudwatch put-metric-data --namespace $METRIC_NAMESPACE --metric-name BackupSucceeded --value 1`. 6. remove the temporary directory. |
| Object names | `leavo-db-YYYY-MM-DD[-LABEL]-vX.Y.Z.dump` and `leavo-uploads-YYYY-MM-DD[-LABEL]-vX.Y.Z.tgz`. The date is UTC, from the moment the run starts; the version is the running Leavo's (FR-019a). If the version can't be read, the run fails with exit code `3`. |
| `--label` | `[a-z0-9-]{1,32}`, for example `pre-upgrade`. Anything else is a usage error. |
| `--dry-run` | Prints the planned commands and object keys, without running pg_dump or uploading |
| Exit codes | `0` success · `2` usage or configuration error · `3` version or dump failed · `4` archive failed · `5` upload failed. A failure to publish the success metric is logged but doesn't change a `0`; the missing-copy alarm catches repeated misses. |
| On a non-zero exit (3–5) | Sends one email from `ALERT_FROM` to `ALERT_TO` with the subject `Leavo backup FAILED on <hostname> (<step>)` and the last 20 log lines. Credentials are removed from the body. If that email also fails, it's logged; the exit code stays the same. |
| Output | One line per step to stdout (`backup: dump ok 12.3 MB`, and so on), collected by journald. Never prints keys, passwords or `SMTP_URL`. |
| Clean-up | The temporary directory is removed on every exit path (`trap`). |
| Concurrency | `flock /run/leavo-backup.lock`: a second run while one is in progress exits with `2`. |

## systemd units

`leavo-backup.service`: `Type=oneshot`, `WorkingDirectory=/opt/leavo`, `ExecStart=/opt/leavo/backup.sh`, `Nice=10`.

`leavo-backup.timer`: `OnCalendar=*-*-* 17:30:00 UTC`, `Persistent=true`, `RandomizedDelaySec=120`.
