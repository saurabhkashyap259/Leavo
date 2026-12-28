# Research: Deploy Leavo to Aktivolabs' AWS on Lightsail

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md) · **Date**: 2026-12-18

Every Technical Context unknown is resolved below. Prices come from the AWS public price list API:
- ap-southeast-1 Lightsail and S3 lists, published 7 December 2026
- EC2, published 14 December 2026
- Route 53 (global), published 10 December 2026.

Re-check prices on the AWS pricing pages before creating anything.

---

## R1. Fixing release-please

**Decision**: Drop the `cargo-workspace` plugin. Use `release-type: simple` for the root package, with `extra-files`:
- a `generic` updater on `Cargo.toml`. The `[workspace.package] version` line carries a `# x-release-please-version` marker.
- a `json` updater on `web/package.json` (`$.version`).

`.release-please-manifest.json` stays `{ ".": "0.1.0" }`.

**Rationale**: The failed run (45998279901) shows that the plugin rejects `version.workspace = true`, which all 7 crates use on purpose: one version for one deployable (Constitution II). The `simple` type with a marker updates exactly one line and doesn't depend on Cargo workspace parsing. `Cargo.lock` is refreshed by the next `cargo build`, and neither CI nor the Dockerfile uses `--locked` for the workspace's own crates.

**Alternatives considered**:
- Keep `release-type: rust` without the plugin. It's unclear whether it bumps `[workspace.package]`, and it risks a second failed release.
- Write explicit versions in every crate. That duplicates the version 7 times and goes against the single-version design.

## R2. One release workflow that works upstream and in the fork

**Decision**: `release.yml` triggers on `push` to `main` and on `push` of tags `v*`.

| Job | Condition |
|-----|-----------|
| `release-please` | `github.event_name == 'push' && github.ref == 'refs/heads/main' && github.repository == 'saurabhkashyap259/Leavo'` |
| `image` | either release-please reported `release_created`, or `startsWith(github.ref, 'refs/tags/v')` |

The version comes from release-please's output, or from `${GITHUB_REF_NAME#v}` on a tag push.

**Rationale**: Tags that release-please creates with `GITHUB_TOKEN` don't start new workflow runs, so upstream builds once, through the release-created path. In the fork, a person pushes the tag, which does start a run, so the fork builds once through the tag path. The fork never runs release-please, so its `main` has no commits of its own, and "Sync fork" always fast-forwards (SC-008).

**Alternatives considered**:
- A separate `fork-image.yml`. That's two copies of the build logic to keep in step.
- `workflow_dispatch` with a version input. It's manual, easy to get wrong, and has no tag to tie the build to.

## R3. Image name

**Decision**: The first step of the `image` job writes `IMAGE=ghcr.io/<lowercased github.repository>` to `$GITHUB_ENV`. It's used for `docker/metadata-action`, `cosign sign`, Trivy's `image-ref` and the compose `sed`.

This gives `ghcr.io/saurabhkashyap259/leavo` upstream and `ghcr.io/aktivolabs/leavo` in the fork.

**Rationale**: Registry references must be lowercase. The repository is `Leavo`, so the cosign and Trivy steps would fail on the first real run.

## R4. Workflows that must not run in the fork

**Decision**: The general rule (FR-005): **every job in every workflow carries the upstream guard, except the jobs in `ci.yml` and the `image` job in `release.yml`.** Today that means adding the R2 condition to:
- `release.yml › release-please`
- `demo-reset.yml` (scheduled; resets the public demo)
- `docs.yml` (publishes GitHub Pages).

A pytest check enforces the rule over all of `.github/workflows/*.yml`, with an explicit allow-list (`ci.yml` and `release.yml › image`), so a new workflow without the guard fails CI.

**Rationale**: FR-005. Scheduled workflows are off in new forks anyway, but the guard keeps that true if someone turns them on.

## R5. Update check and placeholder paths

**Decision**:
- `LATEST_RELEASE_URL` becomes `https://api.github.com/repos/saurabhkashyap259/Leavo/releases/latest`, with a unit test written first.
- The placeholder `leavo-hq/leavo` is replaced with the real upstream path in:
  - `docker-compose.yml`: default `ghcr.io/saurabhkashyap259/leavo:0`
  - `README.md` and `docs/book/src/quickstart.md`: download URLs
  - `docs/book/src/install/*.md` and `operate/upgrade.md`: image references
  - `scripts/ci/upgrade_test.sh`: `REGISTRY_IMAGE` defaults to the lowercased current repository.

**Rationale**:
- FR-007: the instance page should report real releases. Forks should report upstream releases, because upstream is the source.
- Without the `upgrade_test.sh` fix, the upgrade test (Constitution IX) would pull from a registry that doesn't exist once a previous release exists.

**Not changed**: the product name. Task 001's naming concern still applies to any wider launch, but renaming is out of scope here; the spec deploys "Leavo" for internal use.

## R6. Licence

**Decision**: MIT, as decided by the owner on 2026-12-18. It covers:
- `LICENSE` at the root with the standard MIT text and the line `Copyright (c) 2026 Saurabh Kashyap` (the spec assumes the owner; confirm before merging)
- `license = "MIT"` in `[workspace.package]`, with `license.workspace = true` in each crate
- `"license": "MIT"` in `web/package.json`
- a Licence section in the README.

**Rationale**: FR-001. It gives the company a clear right to run and change the fork.

## R7. Server

**Decision**: Lightsail Linux/Unix, blueprint "OS only: Ubuntu 24.04 LTS", 2 GB plan (2 vCPU, 60 GB SSD), `ap-southeast-1a`, named `leavo-prod` with tags `project=leavo` and `env=prod`, plus one attached static IP.

Price: **$12.00 a month** (plan `small_3_0`; it was $11.77 when this was researched, and AWS listed $12.00 on 2026-12-22). That includes a public IPv4 address and a 3 TB transfer allowance, and the static IP is free while attached.

**Rationale**: The constitution's baseline is 1 vCPU and 1 GB for Leavo with Postgres. 2 GB adds room for Caddy, image pulls during upgrades, `pg_dump` and the backup container. Ubuntu LTS gets security updates until 2029, and Docker's apt repository supports it.

**Alternatives considered**:
- The 1 GB plan, $6.86 ($0.0094 an hour). It's the fallback if costs must drop, but has no headroom during upgrades.
- Debian 12. Also fine; the team knows Ubuntu better.
- A Lightsail container service. It needs a separate database, which breaks the budget.

## R8. Admin access and firewall (Clarification Q1)

**Decision**: Lightsail instance firewall (IPv4 and IPv6):

| Port | Source |
|------|--------|
| TCP 80 | any |
| TCP 443 | any |
| TCP 22 | restricted to "Lightsail browser SSH" only (Lightsail's option that limits the port to its own console address ranges) |

Nothing else is open. Admins connect only through the Lightsail console's browser SSH, signed in with their own IAM identity and MFA. The default key pair is kept in the password manager for emergencies; no other keys are added.

**Rationale**: It meets FR-010 and SC-007. An internet scan sees 22 as filtered, because only AWS's console ranges reach it, and only 80 and 443 answer. Access follows the IAM user, so offboarding is one step.

**Who has access (FR-010a)**: one named person, the operator, with their own IAM user and MFA (Clarifications 2026-12-23; the backup admin has no AWS login). The user needs Lightsail, SES, S3 on the backup bucket, Route 53 health checks, CloudWatch, SNS and Budgets. The root user isn't used. Access is removed on the day someone leaves the role.

**Emergency key (FR-010b)**: used only when browser SSH is unavailable. The person:
1. adds a temporary firewall rule for port 22 from their own `/32` address
2. connects with the key from the password manager
3. removes the rule
4. writes the date, person and reason in the runbook's access log.

**Alternatives considered**: SSH from an office IP (no fixed office IP or VPN confirmed); Session Manager (not available on Lightsail without hybrid activation).

**Note**: Docker writes its own iptables rules and bypasses `ufw`. The Lightsail firewall, which sits outside the instance, is the control that counts. Compose doesn't publish Postgres or port 8080 to the host at all.

## R9. HTTPS and routing

**Decision**: Caddy 2 (official image, pinned minor version) in `docker-compose.override.yml`, publishing 80 and 443. Its Caddyfile:
- `https://{$LEAVO_HOST}`: `reverse_proxy leavo:8080`; `/metrics` answers 404; `encode zstd gzip`.
- `http://{$LEAVO_HOST}` and plain `http://` on the IP: `/readyz` is proxied to Leavo (for the health check, R10); everything else redirects with 308 to HTTPS.

Caddy keeps **no access log**: the Caddyfile has no `log` directive (FR-012a). `/readyz` returns only `ready` or `not ready`.

`LEAVO_TRUSTED_PROXIES` is set to the Compose network's subnet, so rate limits see real client addresses. The base `docker-compose.yml` declares no networks, so its services use Compose's `default` network. The override therefore pins **that** network rather than adding a second one: `networks: default: name: leavo-net, ipam: config: [{subnet: 172.30.0.0/24}]`. This way Caddy, Leavo and the database are always on the same subnet, and the trusted-proxy range can't drift from Caddy's real address. A second, separately named network would leave Leavo on `default` and Caddy possibly on another network, and forwarded client addresses would then be ignored.

**Rationale**: FR-009 and FR-010. Certificates are issued and renewed automatically. This builds on `install/vps.md`.

**Alternatives considered**: a Lightsail load balancer with a free certificate ($18 a month; breaks the budget); certbot with nginx (more parts to maintain).

## R10. Health monitoring

**Decision**:

| Check | Details | Alert |
|-------|---------|-------|
| Lightsail metric alarm | `CPUUtilization` > 80% for 2 of 2 five-minute periods | Lightsail notification contact (operator email) |
| Lightsail metric alarm | `StatusCheckFailed` ≥ 1 for 1 period | Lightsail notification contact (operator email) |
| Route 53 health check | HTTP to the static IP, port 80, path `/readyz`, host header `LEAVO_HOST`, every 30 s, failure threshold 3 | CloudWatch alarm in us-east-1 on `HealthCheckStatus < 1` → SNS topic → operator and budget holder by email |

Leavo's `/readyz` returns 503 when the database is unreachable or a migration is pending.

**Missing-copy alert (FR-021a)**:
- After each successful run, `backup.sh` publishes the custom metric `Leavo/Backup › BackupSucceeded = 1` (with `cloudwatch:PutMetricData`, limited by an IAM condition to that namespace).
- A CloudWatch alarm in ap-southeast-1, `leavo-backup-missing`, checks it: period 1 hour, 26 of 26 periods, **missing data treated as breaching**. It notifies the SNS topic `leavo-alerts-sg` in ap-southeast-1, with the same subscribers as `leavo-alerts`.
- The alarm fires when the timer stops, the server is down, or uploads fail, without the server needing to send anything.
- One custom metric and two alarms stay within CloudWatch's always-free allowance (10 metrics, 10 alarms).

**Cost**: Route 53 basic health checks of AWS endpoints are free for the first 50. If a Lightsail static IP is billed as a non-AWS endpoint, it's $0.75. HTTP needs no paid optional features; HTTPS would add $1–2, which is why the health check uses HTTP (R9). One CloudWatch alarm is within the 10 free alarms, and SNS email is within the free tier. **Worst case: $0.75 a month.**

**Rationale**: FR-023, FR-024 and SC-010, with no third-party monitoring service and nothing leaving the company account.

**Alternatives considered**: a free external uptime service (adds an outside party); a cron job on the server (can't see its own outage).

## R11. Email (Clarification Q4)

**Decision**: Amazon SES in ap-southeast-1.
- **Domain identity**: `aktivolabs.com` with Easy DKIM (3 CNAME records).
- **Custom MAIL FROM**: a subdomain such as `ses-bounce.aktivolabs.com`, with its own MX and SPF records.
- **No change to the root SPF record.** DMARC passes through DKIM alignment, and bounces are handled on the subdomain. Google Workspace delivery is untouched (FR-014a).
- Request production access before the pilot (FR-014).
- `SMTP_URL=smtps://<smtp-user>:<smtp-pass>@email-smtp.ap-southeast-1.amazonaws.com:465`, `EMAIL_FROM=Leavo <team mailbox>`: the existing team mailbox at aktivolabs.com, which receives bounces, complaints and replies (Clarifications 2026-12-23). The address is in the vault, not here.
- SMTP credentials: derived from the server's `leavo-backup` access key with AWS's documented SMTP-password conversion for ap-southeast-1, rather than from a separate SMTP IAM user.

**Fallback (FR-014b)**: the Google Workspace SMTP relay (`smtp-relay.gmail.com:587`, TLS required), allowed by the static IP in the Workspace admin console, with `SMTP_URL=smtp://smtp-relay.gmail.com:587?tls=required`. Switching is a one-line change in `.env` and a restart.

**Rationale**: About $0.10 a month at $0.10 per 1,000 emails. The sending identity stays in the company account, and DKIM is signed as aktivolabs.com.

**Alternatives considered**: adding SES to the root SPF record (works, but every edit to the root record risks Gmail delivery); Workspace relay as the main route (couples Leavo to Workspace admin settings; kept as the fallback).

## R12. Secrets

**Decision**: `/opt/leavo/.env`, owned by root with mode 600, containing:
- `DB_PASSWORD`: `openssl rand -hex 24`
- `LEAVO_SECRET_KEY`: `openssl rand -hex 32`
- `SMTP_URL`
- `LEAVO_METRICS_TOKEN`
- `LEAVO_HOST`.

The server's AWS keys are in `/opt/leavo/backup.env`, also mode 600. A copy of both files is kept in the company password manager. Neither file is committed anywhere.

**Rationale**: FR-011. Lightsail instances can't take an IAM role, so a long-lived access key is unavoidable. It belongs to the write-only user `leavo-backup` (spec FR-020) and is rotated yearly (R13).

## R13. Backups

**Decisions**:
- **Snapshots**: Lightsail automatic snapshots at **18:00 UTC (02:00 SGT)**. Lightsail keeps the newest 7. They're billed at $0.05 per GB-month on the data actually used, incrementally: **about $0.50–2.00 a month**.
- **Nightly copy**: a systemd timer at **17:30 UTC (01:30 SGT)** runs `/opt/leavo/backup.sh`. The script:
  1. runs `docker compose exec -T db pg_dump -U leavo -Fc leavo` → `leavo-db-YYYY-MM-DD.dump`
  2. tars the `uploads` volume into `leavo-uploads-YYYY-MM-DD.tgz`, using a throwaway `alpine` container
  3. uploads both with the pinned `amazon/aws-cli` container to `s3://<bucket>/leavo/YYYY/MM/DD/`
  4. on any failure, sends an email through SES (`aws sesv2 send-email`) to the operator and exits with a non-zero code, so the systemd unit shows as failed
  5. on success, publishes the `BackupSucceeded` metric (R10)
6. removes local temporary files in every case.

`backup.sh` sets `AWS_CLI_IMAGE="${AWS_CLI_IMAGE:-amazon/aws-cli:<exact version>}"` on a line after a `# renovate: datasource=docker depName=amazon/aws-cli` comment. A `customManagers` regex rule in `renovate.json` keeps that pin current, as the constitution's "Additional constraints" require. `backup.env` only overrides it when the operator needs to. Caddy's pin in `deploy/lightsail/docker-compose.override.yml` is already picked up by Renovate's built-in `docker-compose` manager.

Object names include the running Leavo version, read with `docker compose exec -T leavo leavo --version`, so each copy states which version it must be restored onto (FR-019a).
- **Bucket**: private, Block Public Access on, owner-enforced object ownership, SSE-S3, lifecycle expiry after **35 days**, and a bucket policy that denies deletes to everyone. Aktivolabs' AWS admin created it with versioning on, which can't be turned off again, so two more lifecycle rules delete noncurrent versions after 7 days and remove expired delete markers. Cost is under $0.10 a month.
- **Server key** (changed 2026-12-28): the write-only user `leavo-backup` (spec FR-020; the deploy kit's `iam-backup-policy.json`) can do:
  - `s3:PutObject` on `arn:aws:s3:::<bucket>/leavo/*`
  - `ses:SendEmail` only with `ses:FromAddress` set to the Leavo sender; Aktivolabs also derives Leavo's SMTP password from this key, so it adds `ses:SendRawEmail` under the same condition
  - `cloudwatch:PutMetricData` only with `cloudwatch:namespace = Leavo/Backup`.

  No List, Get or Delete permissions (FR-020).
- **Encryption (FR-019)**: SSE-S3, with keys managed by AWS. A customer-managed KMS key isn't needed for this data and would add cost and key management.
- **Retention**: 35 days, an assumption pending HR or legal confirmation against PDPA (spec Assumptions).
- **Restore drill** (FR-022), before go-live and every quarter. The temporary instance lives **at most 8 hours**, about $0.13 at $0.0164 an hour, counted within the cap. Create a temporary 2 GB instance with the same Leavo version as the copy, install Docker and the deploy kit, then:
  - an admin with read access downloads the dump and uploads tarball
  - restore them using `operate/backup-restore.md`
  - check the "working again" conditions: counts of employees, leave requests and ledger entries; 3 sampled balances; one attachment; admin sign-in
  - delete the instance.

  The **snapshot route** (SC-006) is proven once before go-live: create an instance from the latest automatic snapshot, run `verify.sh --insecure` against it, and delete it within 8 hours.
- **Snapshots (FR-018a)**: only the operator's IAM user (FR-010a) can reach Lightsail. Snapshots are never exported to EC2, copied to another region or account, or shared.

**Rationale**: FR-018 to FR-022 and SC-006. Two independent copies: the snapshot sits with Lightsail, and the dump in S3 survives the loss of the instance. With the write-only key a compromised server can't read or delete backups (FR-020). It could overwrite one, but the bucket is versioned, so the previous copy stays recoverable for 7 days.

**Alternatives considered**: Lightsail object storage (key permissions are coarser than IAM); snapshots only (lost along with the instance or account resource).

## R14. Hardening the server

**Decision**:
- `unattended-upgrades` installing security updates, with an automatic reboot at **19:00 UTC (03:00 SGT)** if one is needed. That's inside FR-012's 02:30–04:00 SGT window, after the 02:00 snapshot and the 01:30 backup.
- Docker Engine and the Compose plugin from Docker's apt repository.
- `/etc/docker/daemon.json` with `"log-driver": "json-file"`, `"max-size": "10m"`, `"max-file": "5"`. That's at most 50 MB per container, readable only by root (FR-012a).
- A 1 GB swap file with `vm.swappiness=10`.
- The host's time zone stays UTC; the office time zone is set inside Leavo.
- No other services installed.

**Rationale**: FR-012. Logs can't fill the disk, and the swap file protects against memory spikes during image pulls.

## R15. Budget (FR-015 to FR-017)

**Decision**:
- **Activate the `project` cost allocation tag** and tag every resource that supports tags `project=leavo`: the Lightsail instance, static IP and snapshots, the S3 bucket, the SNS topic, the Route 53 health check and the CloudWatch alarm.
- **AWS Budgets** (FR-016): the cost budget `leavo-monthly`, **$20 a month, filtered on `project=leavo`, with taxes included** (the default "Taxes" option on). Alerts at forecast > $13.75, actual > $14.65 and actual > $18.35, to the operator and the budget holder.
  - **Why the tag filter** (changed 2026-12-28): the account is the company's main account, so a whole-account budget would measure all of its work. Tax line items and SES sending usage carry no tags, so the thresholds are the $15, $16 and $20 marks divided by 1.09 to leave room for them.
  - The AWS admin activates the `project` cost allocation tag. It applies only to usage after activation and can take up to 24 hours to appear in Budgets.
- **Cost Anomaly Detection**: not used. On a shared account its monitor would watch all of the company's spend, not Leavo's.

**Expected monthly cost**:

| Item | Cost |
|------|-----:|
| Lightsail 2 GB | $12.00 |
| Snapshots | $0.50–2.00 |
| S3 | < $0.10 |
| SES | about $0.10 |
| Route 53 health check | $0–0.75 |
| CloudWatch, SNS, Budgets | $0 |
| **Total** | **about $12.75–15.05** |

Singapore GST at 9%, if it applies, brings this to about $13.90–16.40. **That's under $20 in every case.**

**Measuring Leavo's cost (FR-015)**: the sum of costs tagged `project=leavo`, plus SES in ap-southeast-1, which only Leavo uses, taken from Cost Explorer after tax. If the account runs nothing else, it's the whole invoice.

**Responding to an alert (FR-016a)**: nothing happens automatically. Within 2 working days, the operator:
- finds the cause in Cost Explorer, grouped by service and tag
- removes anything not on FR-017's allowed list, such as a forgotten drill instance or a manual snapshot
- tells the budget holder the cause and the expected month-end figure.

## R16. The deploy kit in the repository

**Decision**: A new `deploy/lightsail/` folder, generic with no company names (FR-026):
- `docker-compose.override.yml`: Caddy; the `default` network named `leavo-net` with its subnet pinned; Caddy volumes; Leavo's port 8080 no longer published
- `Caddyfile`: uses the `LEAVO_HOST` environment variable
- `backup.sh`: R13
- `leavo-backup.service` and `leavo-backup.timer`
- `verify.sh`: checks after every deploy (see the contracts)
- `README.md`: points to the new `docs/book/src/install/lightsail.md`.

Company values (host, sender, bucket name, alert email) exist only in `.env` and `backup.env` on the server.

**Rationale**: Constitution VIII: company-specific behaviour is configuration, never code. The fork stays identical to upstream.

## R17. Tests, written first (Constitution X)

| Change | Test written first | Where it runs |
|--------|--------------------|---------------|
| Licence (R6) | `scripts/tests/test_licence.py`: LICENSE is MIT; the workspace declares MIT; every crate inherits it; `web/package.json` is MIT | `ci.yml › rust` (pytest) |
| Release config (R1) | `scripts/tests/test_release_config.py`: no `cargo-workspace` plugin; `extra-files` covers `Cargo.toml` and `web/package.json`; the marker is present on the workspace version line | pytest |
| Workflows (R2–R4) | `scripts/tests/test_workflows.py`, using PyYAML: every job in every workflow carries the upstream guard, except the allow-list (`ci.yml` and `release.yml › image`); `image` triggers on tags; `IMAGE` is lowercased before use. Plus `actionlint` | pytest, plus a new `actionlint` step |
| Update URL (R5) | Rust unit test in `crates/api/src/releases.rs`: the URL points at `saurabhkashyap259/Leavo` | `cargo test` |
| Placeholders (R5) | `test_workflows.py` or a new `test_no_placeholders.py`: no `leavo-hq` left in tracked files, except the CHANGELOG | pytest |
| Renovate pins (R13) | `scripts/tests/test_renovate.py`: `renovate.json` has a `customManagers` regex rule for `deploy/lightsail/*.sh`, and `backup.sh` has an annotated, exact `aws-cli` default | pytest |
| `backup.sh` (R13) | `scripts/tests/test_backup_sh.py`, with stub `docker`, `aws` and `date` on `PATH`: correct command order; object keys with the UTC date and the Leavo version; the metric is published only on success; non-zero exit, a failure email and clean-up when the upload fails; no secrets in the output. Plus `shellcheck` | pytest, plus a `shellcheck` step |
| Deploy kit structure (R9, R16) | `scripts/tests/test_deploy_kit.py`: the override resets Leavo's ports, publishes only Caddy's 80 and 443, pins the `default` network `leavo-net` to `172.30.0.0/24` with no other networks, and pins Caddy's version. The Caddyfile has the routes, `/metrics` 404 and no `log`. No company names appear in the kit. `docs/book/src/operate/upgrade.md` keeps its safety steps | pytest |
| `verify.sh` (contracts) | `scripts/tests/test_verify_sh.py`, with stub `curl`, `openssl` and `docker` on `PATH`: checks 1–7 pass and fail correctly, `--insecure` skips the certificate check, and no `.env` values are printed. Plus `shellcheck` | pytest |
| Backup units and IAM (R13) | `scripts/tests/test_backup_units.py`: the timer runs at 17:30 UTC with `Persistent=true`, the service is oneshot, and the IAM policy allows only PutObject, SendEmail with a FromAddress condition, and PutMetricData with a namespace condition | pytest |
| Caddy access log (R9) | the `deploy-kit` job fails if the Caddyfile contains a `log` directive | `deploy-kit` CI job |
| Caddyfile (R9) | `docker run caddy:<pin> caddy validate` on the Caddyfile with a sample `LEAVO_HOST` | a new `deploy-kit` CI job |
| Deploy kit end to end | `scripts/ci/lightsail_kit_smoke.sh`: Compose plus the override, plus the test-only `scripts/ci/smoke.override.yml` (network `leavo-net-smoke-<id>`, subnet `172.31.250.0/24`, so it never joins or clashes with a real `leavo-net`), with Caddy's internal CA for `localhost`. Checks: `verify.sh --insecure` passes; `/metrics` is 404 through Caddy; 8080 and 5432 aren't published; all three services are on the smoke subnet | `deploy-kit` CI job |
| Real infrastructure | Checklists in `quickstart.md`: `verify.sh`, a port scan, a DKIM/SPF check, the restore drill, triggering alerts | Done by the operator |

## R18. Upgrade and rollback

**Decision**:
- **Bring a release to the company**: `git push company origin/main:main` (the company copy is private, so there's no "Sync fork"), then `git push company vX.Y.Z`, then wait for the copy's `release` run.
- **Upgrade the server**, after 20:00 SGT or at a weekend:
  1. `backup.sh --label pre-upgrade`
  2. `docker compose pull`
  3. `docker compose up -d`
  4. `verify.sh`
  5. read the version on Admin › Instance.
- **Before the server uses a build** (FR-004a, FR-006a):
  - `git rev-parse vX.Y.Z` must be the same in the upstream repository and the fork
  - `cosign verify ghcr.io/aktivolabs/leavo:X.Y.Z`, with the fork's `release.yml` identity, must pass
  - the fork restricts creating `v*` tags to admins, using a tag ruleset.
- **Roll back** (FR-030a; only before employees are told the upgrade is finished):
  1. set `LEAVO_IMAGE` to the previous exact version
  2. `docker compose down`
  3. restore the pre-upgrade dump
  4. `docker compose up -d`
  5. `verify.sh`.

  After employees have used the new version, fix forward first. A rollback then needs the HR admin's agreement and a notice listing what must be entered again.
- **Window (FR-030)**: after 20:00 SGT or at weekends, announced at least 1 working day ahead in the all-staff channel, with the interruption kept to 15 minutes or less. Urgent security fixes and outage recovery may happen at any time, with the HR admin informed.
- **Vulnerabilities (FR-004)**: unfixed CRITICAL findings block deployment unless the maintainer and the operator record an acceptance with a reason and a date for fixing. HIGH findings are deployed and tracked in an upstream issue.

## R19. Making the fork the main repository (spec Edge Cases)

**Decision**: If the upstream account becomes unavailable, the operator and the budget holder decide to promote the fork. The steps:
1. change the single constant `UPSTREAM` used in the workflow guards and in the guard test to `aktivolabs/Leavo`
2. change `LATEST_RELEASE_URL`
3. turn on scheduled workflows if they're wanted
4. note the change in the runbook.

Release cutting then works in the fork unchanged. The runbook has this procedure (FR-025).

## R20. First release as a gate (FR-002a)

**Decision**: v0.1.0 is accepted only when:
- the upstream GitHub release has `docker-compose.yml` and `.env.example` attached
- `:0.1.0`, `:0.1` and `:0` exist for amd64 and arm64 in both registries
- `cosign verify` passes for both
- Trivy shows no unfixed critical findings
- `upgrade-test` logs "no previous release yet; skipping" and passes.

**Rationale**: FR-025, FR-030 and SC-008. Migrations only move forward (Constitution IX), so rolling back means restoring the database too.
