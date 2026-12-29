# Data Model: Deploy Leavo to Aktivolabs' AWS on Lightsail

**Feature**: [spec.md](spec.md) · **Date**: 2026-12-18

This feature adds **no database tables, columns or migrations**. Leavo's schema is unchanged from feature 001. The "entities" here are the operational things the deployment creates and depends on: their names, attributes, rules and life cycles. Implementation and checks refer to them by these names.

---

## 1. Repositories

| Entity | Identity | Attributes | Rules |
|--------|----------|------------|-------|
| **Upstream repository** | `github.com/saurabhkashyap259/Leavo` | public; owner: the maintainer; licence MIT | The only place releases are cut (FR-002). Runs `release-please`, `demo-reset` and `docs`. |
| **Company fork** | `github.com/Aktivolabs/Leavo` | **private copy**, not a GitHub fork (a fork of a public repo can't be private); admins from Aktivolabs | `main` matches upstream exactly. It changes only by a fast-forward push of upstream's `main`; force-pushes and deletion are blocked (FR-006). Actions on; scheduled workflows off. Its image `ghcr.io/aktivolabs/leavo` is private. |

**Sync rule**: `fork/main` is always an ancestor of, or equal to, `upstream/main`. Any other state counts as drift and fails the sync check (SC-008).

## 2. Release

| Attribute | Value |
|-----------|-------|
| Version | SemVer `X.Y.Z`, taken from `[workspace.package] version` |
| Tag | `vX.Y.Z`, created upstream by release-please and copied to the fork by an operator |
| Build (image) | `ghcr.io/<lowercase owner>/leavo:X.Y.Z`, `:X.Y`, `:X`. Linux amd64 and arm64. |
| Signature | cosign keyless, tied to the building repository's `release` workflow |
| Scan | Trivy SARIF. No unfixed CRITICAL findings allowed for production (FR-004). |
| Release assets (upstream only) | `docker-compose.yml` (image pointed at the building repository) and `.env.example` |

**Life cycle**:

```
merged to upstream main
  → release PR open
  → release PR merged
  → tag vX.Y.Z and GitHub release created (upstream)
  → upstream image built
  → tag pushed to the fork
  → fork image built
  → deployed to leavo-prod
```

A build with critical findings stops at "fork image built" and isn't deployed.

## 3. AWS resources (all in the Aktivolabs account)

Every resource that supports tags carries `project=leavo`, and `env=prod` where it applies.

| Entity | Name / ID | Region | Key attributes | Monthly cost |
|--------|-----------|--------|----------------|-------------:|
| Lightsail instance | `leavo-prod` | ap-southeast-1a | Ubuntu 24.04 LTS, 2 GB plan; automatic snapshots at 18:00 UTC | $12.00 |
| Static IP | `leavo-prod-ip` | ap-southeast-1 | attached to `leavo-prod` | $0 while attached |
| Instance firewall | on `leavo-prod` | — | see [contracts/network-surface.md](contracts/network-surface.md) | $0 |
| Automatic snapshots | `leavo-prod-auto-*` | ap-southeast-1 | daily, newest 7 kept | $0.50–2.00 |
| S3 bucket | `aktivolabs-leavo-backups` | ap-southeast-1 | private; SSE-S3; owner-enforced; Block Public Access; versioned; current copies expire after 35 days, noncurrent versions after 7; bucket policy denies deletes to everyone | < $0.10 |
| Server IAM user | `leavo-backup`, no console access, one access key | global | write-only (FR-020): `s3:PutObject` under `leavo/`, SES sending from the Leavo sender, `PutMetricData` in `Leavo/Backup`. Its key is used by `backup.sh` and, converted, as the SES SMTP password | $0 |
| SES identity | `aktivolabs.com` | ap-southeast-1 | Easy DKIM; custom MAIL FROM subdomain; production access | about $0.10 |
| SES SMTP credentials | derived from the `leavo-backup` key | global | no separate SMTP user | $0 |
| Route 53 health check | `leavo-prod-readyz` | global | HTTP, static IP:80, `/readyz`, host `leavo.aktivolabs.com`, every 30 s, threshold 3 | $0–0.75 |
| CloudWatch alarm | `leavo-prod-not-ready` | us-east-1 | `HealthCheckStatus < 1`, sends to the SNS topic | $0 (free tier) |
| SNS topic | `leavo-alerts` | us-east-1 | email subscriptions: operator and budget holder (each must confirm); target of the Route 53 alarm | $0 |
| SNS topic | `leavo-alerts-sg` | ap-southeast-1 | the same subscribers; target of the backup-missing alarm | $0 |
| Custom metric | `Leavo/Backup › BackupSucceeded` | ap-southeast-1 | published by `backup.sh` after each successful run | $0 (free tier) |
| CloudWatch alarm | `leavo-backup-missing` | ap-southeast-1 | no `BackupSucceeded` datapoint for 26 hours (missing data counts as breaching); notifies `leavo-alerts-sg` | $0 (free tier) |
| IAM user | the operator | global | own login with MFA; the only person with access to Leavo's resources (FR-010a; the backup admin has no AWS login) | $0 |
| Lightsail alarms | `leavo-prod-cpu`, `leavo-prod-status` | ap-southeast-1 | CPU > 80% for 10 min; StatusCheckFailed ≥ 1 | $0 |
| Budget | `leavo-monthly` | global | $20 a month **filtered on `project=leavo`, taxes included** (FR-016; the account is shared); alerts at forecast > $13.75, actual > $14.65, actual > $18.35 | $0 |
| Cost Anomaly Detection | default monitor | global | on | $0 |

**Allowed** (FR-017): only the resources in this table, plus temporary restore-drill instances named `leavo-restore-YYYYMMDD`, deleted **within 8 hours** of creation. Anything else, such as a managed database, load balancer, CDN distribution, container service, block storage disk or second permanent instance, needs a new approval from the budget holder.

**Snapshots** (FR-018a) are reachable only by the operator's IAM user above. They are never exported, copied to another region or account, or shared.

## 4. Server configuration (`/opt/leavo`)

| File | Owner and mode | Holds | In git? |
|------|----------------|-------|---------|
| `docker-compose.yml` | root 644 | the release asset, unmodified | upstream release asset |
| `docker-compose.override.yml` | root 644 | from `deploy/lightsail/` | yes (generic) |
| `Caddyfile` | root 644 | from `deploy/lightsail/` | yes (generic) |
| `.env` | root **600** | Leavo and Compose settings, including secrets ([contracts/server-env.md](contracts/server-env.md)) | **no** |
| `backup.env` | root **600** | backup bucket, IAM keys, alert addresses | **no** |
| `backup.sh`, `verify.sh` | root 755 | from `deploy/lightsail/` | yes |
| `/etc/systemd/system/leavo-backup.{service,timer}` | root 644 | from `deploy/lightsail/` | yes |

**Docker volumes**: `pgdata` (database), `uploads` (attachments), `caddy-data` (certificates and ACME account), `caddy-config`.

## 5. Backup copies

| Copy | Location and key | Created | Kept | Who can read |
|------|------------------|---------|------|--------------|
| Instance snapshot | Lightsail, `leavo-prod-auto-<timestamp>` | daily at 18:00 UTC | newest 7 | AWS console admins |
| Database dump | `s3://<bucket>/leavo/YYYY/MM/DD/leavo-db-YYYY-MM-DD[-label]-vX.Y.Z.dump` (`pg_dump -Fc`) | daily at 17:30 UTC; also before each upgrade (label `pre-upgrade`) | 35 days | the operator; the server can add copies but not read them (FR-020) |
| Uploads archive | `s3://<bucket>/leavo/YYYY/MM/DD/leavo-uploads-YYYY-MM-DD[-label]-vX.Y.Z.tgz` | with the dump | 35 days | as above |

Dates in object keys are UTC. The `vX.Y.Z` suffix is the Leavo version that was running (FR-019a). A dump can only be restored onto **that same version** (`operate/backup-restore.md`), and then upgraded if needed.

## 6. People and alert routing

| Role | Gets |
|------|------|
| Operator | Lightsail alarms, SNS readiness and backup-missing alerts, budget alerts, backup-failure emails; acts on budget alerts within 2 working days (FR-016a) |
| Backup admin | the same password-manager and repository access as the operator, but no AWS login (FR-010a); covers when the operator is away |
| Budget holder | budget alerts, SNS readiness alerts |
| HR admin (Head of HR) | first Leavo admin; no infrastructure alerts |

Email addresses are recorded only in AWS (notification contacts, SNS subscriptions, budget recipients) and in `backup.env`, never in the repositories.
