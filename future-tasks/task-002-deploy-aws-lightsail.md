# Task 002: Deploy Leavo to Aktivolabs' AWS on Lightsail (under $20 a month)

**Status**: Planned  
**Priority**: HIGH (Production rollout / Cost Reduction)  
**Effort**: ~22–28 hours of engineering, spread over about 1 week, plus the 3-week pilot  
**Date Identified**: 2026-12-18  
**Related Tasks**: Task 001 (Leavo v1, built and merged in PR #1)

---

## Problem Statement

Leavo v1 is built and merged, but it only runs on laptops. To replace Keka it needs to run in production, in Aktivolabs' own AWS account, for about 25 employees.

Constraints set by the company:

| # | Constraint | Source |
|---|------------|--------|
| C1 | Runs in the company's AWS account, using **AWS Lightsail** | Approved; Lightsail access granted |
| C2 | **Total AWS bill for Leavo stays below $20 a month**, all services included | Company approval |
| C3 | Region **Singapore (ap-southeast-1)** | Earlier cost work; closest region to the team |
| C4 | Three-week pilot with one team before everyone moves over | Cost doc, deck and demo video |

Without this task, the Keka subscription can't be cancelled, and the business case (hosting cost only, about $13 a month) isn't realised.

---

## Current State

### Existing Implementation

- **App**: one Docker image (the Rust server with the React app embedded) plus PostgreSQL. The image uses a distroless base, runs as non-root, and is built for amd64 and arm64 ([Dockerfile](../Dockerfile)).
- **Compose file**: [docker-compose.yml](../docker-compose.yml) runs `leavo` and `postgres:18`, with `pgdata` and `uploads` volumes and a `.env` file.
- **Install and operations docs**:
  - [install/vps.md](../docs/book/src/install/vps.md): Compose plus Caddy for automatic HTTPS. It already names Lightsail as a target.
  - [operate/backup-restore.md](../docs/book/src/operate/backup-restore.md)
  - [operate/upgrade.md](../docs/book/src/operate/upgrade.md)
  - [operate/monitoring.md](../docs/book/src/operate/monitoring.md)
- **Health**: `GET /healthz` (the process is up) and `GET /readyz` (the database answers and no migration is pending). `GET /metrics` serves Prometheus metrics, protected by `LEAVO_METRICS_TOKEN`.
- **Configuration**: [.env.example](../.env.example) lists the required settings: `DB_PASSWORD`, `LEAVO_BASE_URL`, `LEAVO_SECRET_KEY`, `SMTP_URL` and `EMAIL_FROM`. Optional settings include `LEAVO_TRUSTED_PROXIES`, `LEAVO_METRICS_TOKEN`, `LEAVO_UPDATE_CHECK` and the S3 storage options.
- **Keka import**: [scripts/keka_import.py](../scripts/keka_import.py) and the importers crate.

### Blocker found while writing this task: no image has been published

The `release` workflow failed on the merge of PR #1 (run 45998279901, 2026-11-27):

```
release-please failed: cargo-workspace (saurabhkashyap259/Leavo):
package manifest at crates/core/Cargo.toml has an invalid [package.version]
```

The `cargo-workspace` plugin in [release-please-config.json](../release-please-config.json) doesn't accept `version.workspace = true`, which every crate uses. As a result:
- no release has been created
- no image exists on GHCR
- `docker-compose.yml` still points at the placeholder `ghcr.io/leavo-hq/leavo:1`.

There's a second problem waiting behind the first. In [release.yml](../.github/workflows/release.yml), `IMAGE` is `ghcr.io/${{ github.repository }}`, which is `ghcr.io/saurabhkashyap259/Leavo`. Image names must be lowercase. `docker/metadata-action` lowercases the tags, but the `cosign sign "${IMAGE}@…"` and Trivy steps use the raw value, so they would fail.

### Repository ownership and licence

- The code lives in a **personal, public** repository, `github.com/saurabhkashyap259/Leavo`, and stays there. Ownership is **not** transferred.
- The repository has **no LICENSE file** yet. Without one the code is "all rights reserved", so the company has no written right to run or change it. **Decided: MIT**, added in Phase 0a.
- The company deploys from **its own fork** in the Aktivolabs GitHub organisation (`github.com/aktivolabs/Leavo`). The fork builds the company's own image, `ghcr.io/aktivolabs/leavo`. See Repository and image flow below.

**Limitations**:
- Nothing can be deployed until a licence is added and an image is published (Phase 0).
- Lightsail has no arm64 instances, so the amd64 image is the one that runs.
- Lightsail's managed database ($15 a month) and load balancer ($18 a month) would each break the $20 budget on their own. Postgres and HTTPS must run on the instance.

---

## Proposed Solution

### High-Level Approach

Run everything on **one Lightsail Linux instance in Singapore** (2 GB plan) with Docker Compose:

- **Caddy** handles HTTPS automatically with Let's Encrypt.
- **Leavo** and **PostgreSQL** run as in the shipped Compose file.
- **Amazon SES** in the same region sends email.
- **Backups**:
  - Lightsail automatic daily snapshots protect the whole server.
  - A nightly `pg_dump` and a copy of the uploads go to a private S3 bucket in the same account, as an off-server copy.
- **AWS Budgets** emails people well before the bill gets near $20.

```
            HTTPS 443                                   SMTP 465
 Browser ──────────────▶ ┌───────── Lightsail 2 GB (ap-southeast-1) ─────────┐ ─────────▶ Amazon SES
                         │  Caddy ──▶ leavo:8080 ──▶ postgres:18              │
                         │           (uploads volume)   (pgdata volume)      │
                         │  backup (cron, nightly) ───────────────────────────┼──▶ S3 bucket (dumps, 35-day expiry)
                         └────────────────────────────────────────────────────┘
                           Lightsail automatic snapshots (daily, keep 7)
```

### Monthly budget (Singapore list prices, USD, before tax)

| Item | Cost per month | Notes |
|------|---------------:|-------|
| Lightsail Linux, 2 GB memory, 2 vCPUs, 60 GB SSD | $11.77 | $0.01612 an hour × 730 h. Includes a public IPv4 address and 3 TB of transfer. A static IP is free while attached. |
| Lightsail automatic snapshots, 7 kept | about $0.50–2.00 | $0.05 per GB-month. Snapshots are incremental, and only about 6–10 GB of the disk is in use. |
| S3 bucket for nightly dumps, 35-day expiry | under $0.10 | A few hundred MB at most |
| Amazon SES | about $0.10 | Under 1,000 emails a month at $0.10 per 1,000 |
| DNS | $0–0.50 | $0 if aktivolabs.com DNS stays with its current provider. $0.50 only if a new Route 53 hosted zone is needed. |
| Monitoring and budget alerts | $0 | Lightsail metric alarms and AWS Budgets, both used within their free allowances |
| **Total** | **about $12.50–14.50** | **Leaves $5.50 or more of headroom under $20** |

Singapore GST (9%), if it applies to the account, brings the total to about $13.60–15.80, which is still under $20.

### Repository and image flow

```
 github.com/saurabhkashyap259/Leavo  (upstream, personal, public; owner keeps it)
   │  development, PRs, release-please → tags vX.Y.Z
   │
   │  "Sync fork" (main)  +  push the new tag to the fork
   ▼
 github.com/aktivolabs/Leavo  (company fork, public; Aktivolabs admins)
   │  tag push vX.Y.Z → release.yml builds, signs and scans the image
   ▼
 ghcr.io/aktivolabs/leavo:X.Y.Z, :X.Y, :X  (company package)
   │  docker compose pull
   ▼
 Lightsail leavo-prod
```

Rules that keep the fork easy to sync:
- **Releases are cut only upstream.** release-please runs only when `github.repository` is the upstream repository. The fork never creates release PRs, CHANGELOG commits or version bumps of its own. Its `main` stays identical to upstream, so "Sync fork" never conflicts.
- **The fork builds images from tags.** `release.yml` builds the image when a `v*` tag is pushed. The image name comes from the repository it runs in, lowercased. The same workflow therefore produces `ghcr.io/saurabhkashyap259/leavo` upstream and `ghcr.io/aktivolabs/leavo` in the fork, with no edits.
- **Upstream-only workflows are guarded.** The `demo-reset` (scheduled) and `docs` (GitHub Pages) workflows run only in the upstream repository, so the fork doesn't touch the demo or publish a second docs site.
- **Company-specific files never go into either repository.** That covers `.env`, the Caddyfile with the real host name, and credentials. They live on the server and in the password manager. Company-only changes to code are avoided. If one is ever needed, it goes upstream as a PR, so the fork never drifts.
- The fork is public because a fork of a public repository must be. That's fine because nothing secret is in it.

**Budget guardrails** (part of the work, not optional):
- An AWS Budget of $20 a month on the whole account, with taxes included, since the account runs only Leavo. That way tax and SES, which can't be tagged, are counted. If the account is ever shared, filter on `project=leavo` and use thresholds of $13.75, $14.65 and $18.35. Alerts:
  - forecast above $15
  - actual above $16
  - actual above $20
- Recipients: the deployer and the person who approved the spend.
- Don't enable a Lightsail managed database, load balancer, CDN distribution, container service or extra block storage. Each of these alone costs $10–18 a month.
- Keep only one instance. Delete the temporary restore-drill instance the same day it's created.

**Prices** come from the AWS public price list for ap-southeast-1, published 7 Dec 2026 (Lightsail) and 14 Dec 2026 (EC2). Re-check them on the Lightsail pricing page before creating anything.

### Key design decisions

| Decision | Choice | Why | Rejected |
|----------|--------|-----|----------|
| Instance size | 2 GB ($12) | Leavo needs about 1 GB with Postgres (SC-013). 2 GB leaves room for Caddy, the backup job and upgrades with no memory pressure. | 1 GB ($7): it fits, but has no headroom during `docker compose pull` and Postgres maintenance. Keep it as the fallback if the budget ever tightens. |
| Database | Postgres in Compose on the instance | Costs nothing extra; it's the setup the project is designed and tested for | Lightsail managed database ($15) or RDS ($21+): either breaks the budget |
| HTTPS | Caddy with Let's Encrypt | Free, renews itself, and is already documented in `install/vps.md` | Lightsail load balancer ($18): breaks the budget |
| Email | Amazon SES, ap-southeast-1, SMTP on port 465 | Costs cents, stays in the company account, and DKIM-signs with aktivolabs.com | Google Workspace SMTP relay: also free and a good fallback if SES production access is slow |
| File uploads | Local `uploads` volume, included in the snapshot and the nightly copy | Simplest option; files are small and few | S3 as the main store: possible later with `STORAGE=s3` |
| Off-server backup | Nightly `pg_dump -Fc` and an uploads tarball to S3, uploaded with an IAM user that can only write | Snapshots live with the instance, so a second copy elsewhere protects against account or instance mistakes | Snapshots alone |
| Code ownership | Upstream stays in the personal repository; the company deploys from a fork in its GitHub org, under an open-source licence | The owner keeps the code. The company controls exactly what runs in production and keeps its code and images even if the personal account goes away. | Transfer to the company org: the owner chose not to. Private mirror: it needs a hand-maintained sync job and hides the link to upstream. Deploying straight from the personal image: production would depend on a personal account. |
| Image source | `ghcr.io/aktivolabs/leavo:<major>`, built by the fork, public, pinned to the major version | Company-owned package, the same build as upstream, and it matches the upgrade path in `operate/upgrade.md` | Personal `ghcr.io/saurabhkashyap259/leavo`: wrong owner for production. Building on the instance: Rust release builds need more than 2 GB and take a long time. |

---

## Implementation Steps

### Phase 0: Licence, fork and first company image (5–6 hours)

Tests come first, as on the rest of the project.

**0a. Licence (upstream)**
- [ ] Licence: **MIT** (decided 2026-12-18). Let whoever handles IP at Aktivolabs know that the company runs Leavo under MIT from the owner's repository.
- [ ] Add `LICENSE` with the standard MIT text and the copyright holder's name and year to the root of the repository. Set `license = "MIT"` in `[workspace.package]` in [Cargo.toml](../Cargo.toml), with `license.workspace = true` in each crate, and `"license": "MIT"` in [web/package.json](../web/package.json). Add a licence section to the README.

**0b. Fix the release pipeline (upstream)**
- [ ] Fix release-please. Either remove the `cargo-workspace` plugin and keep `release-type: rust` on the root, checking that it bumps `[workspace.package] version` in the root [Cargo.toml](../Cargo.toml), or switch to `release-type: simple` with `extra-files` on `Cargo.toml` and an `x-release-please-version` marker. Check with `release-please release-pr --dry-run` before merging.
- [ ] Split [release.yml](../.github/workflows/release.yml) so it works in both repositories:
  - the `release-please` job runs on push to `main` only when `github.repository == 'saurabhkashyap259/Leavo'`
  - the `image` job runs when a `v*` tag is pushed (in either repository), and also when upstream release-please creates a release
  - it takes the version from the tag (`${GITHUB_REF_NAME#v}`) when triggered by a tag.
- [ ] Set the image name once, lowercased, from the repository it runs in: `IMAGE=ghcr.io/$(echo "$GITHUB_REPOSITORY" | tr '[:upper:]' '[:lower:]')`, written to `$GITHUB_ENV`. Use it for metadata, cosign, Trivy and the compose `sed`.
- [ ] Add `if: github.repository == 'saurabhkashyap259/Leavo'` to the jobs in `demo-reset.yml` and `docs.yml`.
- [ ] Point the update check at the real releases. `LATEST_RELEASE_URL` in [crates/api/src/releases.rs](../crates/api/src/releases.rs) still uses the placeholder `leavo-hq/leavo`. Change it to `saurabhkashyap259/Leavo`, update the test that covers it first, and consider letting `LEAVO_UPDATE_CHECK_URL` override it.
- [ ] Make the release asset `docker-compose.yml` point at the image of the repository that built it. The `sed` already does this once `IMAGE` is set as above.
- [ ] Merge the release PR, which produces `v0.1.0` and `ghcr.io/saurabhkashyap259/leavo:0.1.0`. This upstream image is a check that the pipeline works; production won't use it.

**0c. Create the company fork**
- [ ] Ask an Aktivolabs GitHub org owner to fork `saurabhkashyap259/Leavo` into the org, keeping the name `Leavo`. Only `main` needs copying, so leave "Copy the main branch only" ticked. Org owners and one or two engineers get admin on the fork; the upstream owner gets write access.
- [ ] In the fork's settings:
  - turn on Actions (forks start with workflows off)
  - leave scheduled workflows off
  - allow GitHub Actions to create and publish packages (Settings › Actions › General › Workflow permissions: read and write)
  - protect `main`: no direct pushes except sync, no force pushes.
- [ ] Push the release tag to the fork:

  ```bash
  git remote add company https://github.com/aktivolabs/Leavo.git
  git fetch origin --tags
  git push company v0.1.0
  ```

  The tag push runs `release.yml` in the fork and builds `ghcr.io/aktivolabs/leavo:0.1.0`, `:0.1` and `:0`.
- [ ] Confirm that:
  - the three tags exist for linux/amd64
  - `cosign verify ghcr.io/aktivolabs/leavo:0.1.0` passes against the fork's workflow identity
  - the Trivy result has no unfixed CRITICAL findings.
- [ ] In the org's package settings, make `ghcr.io/aktivolabs/leavo` **public**, so the server can pull without a token, and link it to the fork. If the org doesn't allow public packages, create a fine-grained read-only token for the server and store it in the password manager.
- [ ] Run [scripts/ci/install_smoke.sh](../scripts/ci/install_smoke.sh) locally against `ghcr.io/aktivolabs/leavo:0.1.0`.

### Phase 1: AWS account preparation (2 hours)

- [ ] Confirm with IT who owns the AWS account and get a named IAM user or SSO role for the deployer. Use MFA, and don't use the root user.
- [ ] Restrict the deployer to Lightsail, SES, the one S3 bucket and Budgets in ap-southeast-1.
- [ ] Create the **AWS Budget** and its alerts as listed under Budget guardrails. Turn on Cost Anomaly Detection, which is free.
- [ ] Agree on the address, for example `leavo.aktivolabs.com`, and who can add DNS records for aktivolabs.com.
- [ ] Decide which email sends from Leavo, for example `Leavo <leave@aktivolabs.com>`.

### Phase 2: Email with SES (2 hours, plus up to 24 hours waiting on AWS)

- [ ] In SES (ap-southeast-1), verify the domain `aktivolabs.com` with Easy DKIM by adding 3 CNAME records. Add or extend SPF and DMARC so they include SES, coordinating with whoever runs the existing mail.
- [ ] Request **production access**, which moves SES out of its sandbox. This needs a short use-case description: transactional sign-in codes and approval notifications for about 25 internal users. Start it early because approval can take a day.
- [ ] Create SMTP credentials, which creates an IAM user limited to `ses:SendRawEmail`. Store them in the company password manager.
- [ ] Test sending to a team inbox from the CLI or the console.
- [ ] Fallback if production access is delayed: use the Google Workspace SMTP relay, keeping the same `EMAIL_FROM`.

### Phase 3: Lightsail instance (3 hours)

- [ ] Create the instance:
  - Linux/Unix, OS only, **Ubuntu 24.04 LTS**, ap-southeast-1a, **2 GB plan**
  - name `leavo-prod`, tags `project=leavo`, `env=prod`
  - a new SSH key pair, stored in the password manager.
- [ ] Attach a **static IP**, which is free while attached.
- [ ] Set the **Lightsail firewall**:
  - allow TCP 443 and 80 from anywhere (Caddy needs 80 for the Let's Encrypt challenge and the redirect)
  - allow TCP 22 only from the office or VPN IP, or use Lightsail's browser SSH
  - block everything else.
- [ ] Turn on **automatic snapshots** at a quiet hour, such as 02:00 SGT. Lightsail keeps the last 7.
- [ ] Harden the OS:
  - `unattended-upgrades` on
  - SSH password login off
  - a 1 GB swap file
  - time zone UTC on the host (Leavo handles office time zones itself)
  - `fail2ban` optional.
- [ ] Install Docker Engine and the Compose plugin from Docker's apt repository. Turn on Docker log rotation in `/etc/docker/daemon.json` with `json-file`, `max-size 10m` and `max-file 5`.
- [ ] Add a CPU alarm (above 80% for 10 minutes) and a status-check alarm in Lightsail, notifying the deployer's email.

### Phase 4: Deploy Leavo (3–4 hours)

- [ ] In `/opt/leavo`, put the release's `docker-compose.yml`, a `docker-compose.override.yml` that adds Caddy and removes the public 8080 port (as in `install/vps.md`), and a `Caddyfile`:

  ```
  leavo.aktivolabs.com {
      encode zstd gzip
      @metrics path /metrics
      respond @metrics 404
      reverse_proxy leavo:8080
  }
  ```

- [ ] Write `.env` with `chmod 600` and the root owner:
  - `DB_PASSWORD`: from `openssl rand -hex 24`
  - `LEAVO_SECRET_KEY`: from `openssl rand -hex 32`
  - `LEAVO_BASE_URL=https://leavo.aktivolabs.com`
  - `SMTP_URL=smtps://<ses-user>:<ses-pass>@email-smtp.ap-southeast-1.amazonaws.com:465`
  - `EMAIL_FROM`
  - `LEAVO_TRUSTED_PROXIES`: the Compose network range, for example `172.16.0.0/12`
  - `LEAVO_IMAGE=ghcr.io/aktivolabs/leavo:0`
  - `LEAVO_METRICS_TOKEN`.

  Put a copy of `.env` in the password manager, because a restore needs it.
- [ ] Add the DNS **A record** `leavo.aktivolabs.com` pointing to the static IP. Wait for it to resolve, then run `docker compose up -d`.
- [ ] Check:
  - `https://leavo.aktivolabs.com/readyz` returns 200
  - the certificate is valid
  - port 8080 isn't reachable from outside
  - `/metrics` returns 404 publicly.
- [ ] Get the setup token (`docker compose logs leavo | grep "Setup token"`) and run the setup wizard:
  - Organisation: Aktivolabs; domain: aktivolabs.com; office time zone: Asia/Singapore (confirm)
  - First admin: Khairiyah (Head of HR); leave policies as HR confirmed; holiday pack.
- [ ] Do an end-to-end check with real mailboxes: sign-in code arrives in under 30 s, a request goes in, the approver gets the email, and the approval shows on the dashboard.

### Phase 5: Backups and restore drill (3–4 hours)

- [ ] Create a private S3 bucket, for example `aktivolabs-leavo-backups`, in ap-southeast-1:
  - block all public access and enforce bucket-owner ownership
  - SSE-S3 encryption
  - a lifecycle rule that deletes objects after **35 days**.
- [ ] Create IAM user `leavo-backup` with `s3:PutObject` on that bucket's prefix only. It gets no read and no delete, so a compromised server can't remove or read old backups.
- [ ] Add a nightly job at 01:30 SGT (host cron or a small `backup` service in the override) that:
  - runs `pg_dump -Fc` from the `db` container
  - tars the `uploads` volume
  - uploads both with `aws s3 cp` using the backup user's keys
  - logs success or failure
  - optionally sends a one-line SES email or pings an external free heartbeat on failure.
- [ ] Before go-live, run a **restore drill**:
  - create a temporary 2 GB instance from last night's snapshot, or a fresh one
  - restore the dump and uploads per `operate/backup-restore.md`
  - confirm the data and that sign-in works
  - **delete the instance the same day**; it costs a few cents.
- [ ] Write a one-page runbook at `docs/book/src/operate/aktivolabs-lightsail.md`, or keep it in the company wiki, covering:
  - where everything is
  - how to upgrade, restore and rotate secrets
  - who to call.

### Phase 6: Pilot and go-live (3–4 hours of engineering, over the 3-week pilot)

- [ ] Import Keka balances for the pilot team with `scripts/keka_import.py`, then compare balances with HR before they're published.
- [ ] Run a **three-week pilot** with one team. Watch for email delivery problems, the CPU alarm and the budget.
- [ ] Fix pilot issues and record any changes in **Notes** below.
- [ ] Import the remaining employees, announce the switch, and keep Keka read-only until its contract ends.
- [ ] After the first full month, check the actual bill against the budget and record it here.

### Phase 7: Ongoing operations (about 1 hour a month)

- [ ] When upstream cuts a release (`vX.Y.Z`), bring it to the company:
  1. In the fork, press **Sync fork** on `main`, or run `gh repo sync aktivolabs/Leavo`.
  2. Push the tag: `git fetch origin --tags && git push company vX.Y.Z`.
  3. Wait for the fork's `release` workflow to publish `ghcr.io/aktivolabs/leavo:X.Y.Z`, and check that it's signed and scanned.
- [ ] Each month, or after a release:
  - take a manual `pg_dump`
  - `docker compose pull && docker compose up -d`
  - check `/readyz`
  - skim Admin › Instance.
- [ ] Every quarter, restore the latest S3 dump onto a temporary instance and delete it the same day.
- [ ] Every year, rotate the SES SMTP credentials and the backup user's keys (see `operate/secret-rotation.md`).

---

## Success Criteria

### Cost
- [ ] AWS bill for Leavo **under $20 a month**, with about $13–15 expected, confirmed on the first full monthly bill
- [ ] Budget alerts tested: each alert's recipients confirmed in AWS Budgets

### Service
- [ ] `https://leavo.aktivolabs.com` serves Leavo over a valid certificate; HTTP redirects to HTTPS
- [ ] Dashboard p95 under 1.5 s for the team (SC-003); sign-in codes delivered in under 30 s (SC-004)
- [ ] `/readyz` monitored; Lightsail alarms reach the deployer

### Security
- [ ] Only ports 80 and 443 are open publicly; SSH is limited or uses browser SSH; Postgres and 8080 aren't reachable from outside
- [ ] Secrets exist only in `.env` (chmod 600) and the password manager; nothing is in git
- [ ] The backup IAM user can write but can't read or delete

### Recovery
- [ ] Restore drill passed: data and sign-in confirmed on a fresh instance in under 1 hour
- [ ] Recovery point under 24 hours (nightly dump plus daily snapshot)

### Rollout
- [ ] Pilot team uses Leavo for 3 weeks with no unresolved balance disputes
- [ ] All about 25 employees onboarded; Keka no longer needed for leave

---

## Files Modified

**New files**:
- `future-tasks/task-002-deploy-aws-lightsail.md` (this task)
- `deploy/lightsail/docker-compose.override.yml` (Caddy and the backup job, if they're kept in the repo)
- `deploy/lightsail/Caddyfile`
- `deploy/lightsail/backup.sh` (nightly `pg_dump` and uploads to S3)
- `docs/book/src/install/lightsail.md` (a generic Lightsail guide for other self-hosters, without company names)

**New files (upstream)**:
- `LICENSE` (MIT)

**Modified files**:
- `Cargo.toml` and `web/package.json`: `license` field
- `README.md`: licence section; note that releases are cut upstream and forks build images from tags
- `release-please-config.json`: fix the `cargo-workspace` failure
- `.github/workflows/release.yml`: release-please only upstream; image job on `v*` tags; lowercase image name from the running repository for metadata, cosign, Trivy and `sed`
- `.github/workflows/demo-reset.yml`, `.github/workflows/docs.yml`: run only in the upstream repository
- `crates/api/src/releases.rs`: real release URL for the update check
- `docker-compose.yml`: real default image path
- `docs/book/src/SUMMARY.md`: link the Lightsail page
- `future-tasks/README.md`: add this task

**Company fork**: no file changes. Its `main` always equals upstream; only its settings (Actions, packages, branch protection) differ.

**Kept out of both repositories**: `.env`, SES credentials, SSH keys, backup IAM keys, and Aktivolabs-specific hostnames in public docs.

---

## Testing Requirements

- **Release pipeline, upstream**: a dry run of release-please passes. After the release, `docker pull --platform linux/amd64 ghcr.io/saurabhkashyap259/leavo:0.1.0` works and `cosign verify` passes.
- **Release pipeline, fork**:
  - pushing `v0.1.0` to the fork publishes `ghcr.io/aktivolabs/leavo:0.1.0`
  - the fork has no release-please run, no demo-reset run and no docs deployment
  - the image digest's contents match the upstream build of the same tag (same Dockerfile, same commit)
  - `install_smoke.sh` passes against the fork's image.
- **Sync check**: after a later upstream commit, "Sync fork" fast-forwards with no conflicts and no merge commit.
- **Backup script**: test `backup.sh` locally against the Compose stack and a test bucket, or MinIO. It must:
  - produce a dump that `pg_restore --list` reads
  - produce an uploads archive that extracts
  - exit non-zero and report when the upload fails.
- **Deployment checks**, in a short script or checklist run after every deploy and upgrade:
  - `/readyz` is 200
  - the certificate is valid for more than 14 days
  - `curl -s -o /dev/null -w '%{http_code}' https://leavo.aktivolabs.com/metrics` returns 404
  - `nc -z <static-ip> 8080` and `5432` fail.
- **Email**: a real sign-in code reaches a Gmail and an Outlook address with DKIM=pass and SPF=pass in the headers.
- **Restore drill**: see Phase 5.
- **Load**: optional. A short k6 run with 30 virtual users against the production instance before go-live confirms SC-013 on this hardware. Don't run it during working hours.

---

## Expected Impact

- **Cost**: Keka subscription replaced by about $13–15 a month of AWS, or about $160–180 a year, inside the $20 cap.
- **Ownership**: leave data stays in the company's AWS account in Singapore.
- **Reliability**: daily snapshots and an off-server nightly dump, with a tested restore.
- **Reusability**: the Lightsail guide and scripts help other self-hosters, which supports Task 001's open-source adoption goals (O6, O7, O8).

---

## Dependencies

**Required**:
- ✅ Task 001: Leavo v1 built and merged (PR #1, 2026-11-27)
- ✅ Company approval and Lightsail access
- ✅ Licence chosen: MIT (2026-12-18)
- ✅ GitHub org: `aktivolabs`
- ❌ LICENSE file added upstream (Phase 0a)
- ❌ An `aktivolabs` org owner to create the fork (Phase 0c)
- ❌ Company image published from the fork (Phase 0c)
- ❌ DNS access for aktivolabs.com (Phase 1)
- ❌ SES production access (Phase 2; can take up to a day)
- ❌ HR-confirmed leave policies and the Keka export (Phase 6)

---

## Risk Mitigation

1. **The bill creeps past $20** because a managed database, load balancer or extra instance is added, or a drill instance is left running.
   - **Mitigation**: budget alerts at $15 forecast, $16 and $20; the "don't enable" list above; tags on every resource; a check of the bill after month one.
2. **SES production access is delayed or denied.**
   - **Mitigation**: start Phase 2 first; fall back to the Google Workspace SMTP relay with the same sender.
3. **The single instance fails or is deleted by mistake.**
   - **Mitigation**: daily snapshots and an S3 dump; restore drill before go-live; target restore time under 1 hour. Turn on Lightsail **deletion protection**, if it's offered for the instance, or restrict delete permissions.
4. **The server runs out of memory during an upgrade.**
   - **Mitigation**: 2 GB plan plus 1 GB swap; upgrade outside working hours; pin to the major image tag.
5. **Let's Encrypt fails** because of DNS or a closed port 80.
   - **Mitigation**: confirm the A record before the first `up`; keep port 80 open; Caddy retries by itself.
6. **The release image has a vulnerability.**
   - **Mitigation**: Trivy in the release job; Renovate keeps the base image updated; monthly `docker compose pull`.
7. **Lightsail blocks outbound port 25.**
   - **Mitigation**: not a problem here, because SES is used on port 465 (SMTPS).

8. **The fork drifts from upstream** because someone commits to the fork directly, and "Sync fork" starts to conflict.
   - **Mitigation**: branch protection on the fork's `main`; all code changes go upstream as PRs; the Sync check in Testing Requirements.
9. **The upstream personal account becomes unavailable.**
   - **Mitigation**: the fork keeps the full history, tags and images, and can become the main repository on its own; the licence gives the company the right to continue.
10. **Someone forgets to bring a release to the fork**, so the server keeps running an old version.
    - **Mitigation**: the monthly upkeep step; Admin › Instance shows when a newer version exists, once Phase 0b points the update check at the upstream releases.

**Rollback**: if an upgrade misbehaves, `docker compose down`, set `LEAVO_IMAGE` back to the previous exact version, restore the pre-upgrade dump, and `up -d`. The worst case is restoring last night's snapshot to a new instance and moving the static IP to it.

---

## Future Enhancements

- Move uploads to S3 (`STORAGE=s3`) so the instance holds only the database.
- A free external uptime monitor on `/readyz` with alerts to a Slack channel.
- A GitHub Action that deploys new releases over SSH after approval.
- A scheduled workflow in the fork that syncs `main` and copies new upstream tags automatically, so step 1–2 of each release become a review of an automatic PR.
- A move to the 1 GB plan ($7) if a month of metrics shows memory use comfortably below 1 GB.
- Single sign-on with Google Workspace (a v2 feature in Task 001's roadmap).

---

## Decisions from the pre-implementation checklist (2026-12-18)

All 40 items in `specs/002-lightsail-deploy/checklists/deploy.md` are settled. The main ones:

- **Access**: only two named people, the operator and one backup admin, have AWS access. Each has their own login with MFA, and the root user isn't used. The emergency SSH key is used only if browser SSH is down. Port 22 is then opened to one `/32` address for that session, and the use is logged in the runbook.
- **Secrets**: kept in a Leavo production vault in the password manager that only those two can read. SES and backup keys are rotated yearly and when someone leaves. The signing key and database password are rotated only if a compromise is suspected.
- **Privacy**: Caddy keeps no access log, and container logs are capped at 50 MB per service. Snapshots are never exported or shared. Backups use SSE-S3. The public HTTP `/readyz` endpoint is accepted, since it shows only ready or not ready.
- **Cost**: the cap is judged on the invoice after tax. It covers resources tagged `project=leavo` plus SES in Singapore. FR-017 now lists the only resources allowed. Alerts trigger no automatic action; the operator responds within 2 working days. Restore-drill instances run at most 8 hours and count toward the cap. Moving to the 1 GB plan is considered if the forecast is above $18 for two months running.
- **Backups**: RPO is 24 h and RTO 1 h, by snapshot or by off-server copy. Each copy's name records the Leavo version. A `BackupSucceeded` metric feeds an alarm that fires after 26 hours without a backup, and missing data counts as breaching. The alert goes to SNS `leavo-alerts-sg`. The restore drill runs every quarter. "Working again" means:
  - record counts match
  - 3 sampled balances match
  - one attachment opens
  - an admin can sign in.
- **Maintenance**: announced at least 1 working day ahead in the all-staff channel, with at most 15 minutes of interruption. Urgent fixes and outages are allowed any time. A rollback happens only before the upgrade is announced as finished; after that, the operator fixes forward or, with HR's agreement, restores and gives notice.
- **Pipeline**:
  - Every workflow job carries the upstream guard except `ci.yml` and `release.yml › image`, and a test enforces this.
  - The fork has a `v*` tag ruleset, so only admins can create tags. A fork tag must point at the same commit as the upstream tag.
  - `cosign verify` runs before each deploy.
  - CRITICAL findings block a deploy unless an acceptance is recorded. HIGH findings are tracked in an issue.
  - v0.1.0 has explicit acceptance criteria (FR-002a).
  - The procedure for promoting the fork if upstream is lost is documented (research R19).
- **After /speckit-analyze**:
  - the budget covers the whole account with taxes included
  - SC-004, SC-005 and SC-010 have measurement tasks, with SC-005 using Leavo's `/metrics` latency histogram from inside the server
  - the aws-cli pin in `backup.sh` is Renovate-managed, with a test
  - 93 tasks in `specs/002-lightsail-deploy/tasks.md`.
- **Still to confirm**: that the AWS account is used only for Leavo; the MIT copyright holder, 35-day retention under PDPA (HR or legal), the public company image (IT), and whether GST applies.

## Notes

- Lightsail plan prices include the public IPv4 address and a data transfer allowance (3 TB on the 2 GB plan). That's why Lightsail is about $12 where EC2 with RDS is about $41 and Fargate with an ALB is about $70–80 (see the cost doc).
- The existing [install/aws.md](../docs/book/src/install/aws.md) describes the Fargate, RDS and ALB setup. That setup is over budget for this deployment, so a separate Lightsail page is proposed.
- Effort split: Phase 0 5–6 h, Phase 1 2 h, Phase 2 2 h, Phase 3 3 h, Phase 4 3–4 h, Phase 5 3–4 h, Phase 6 3–4 h. Total about 22–28 h.
- **Decided 2026-12-18**: the repository stays in the owner's personal account; ownership is not transferred. The company deploys from a fork at `github.com/aktivolabs/Leavo`, and the code is licensed under **MIT**.

---

## References

**Documentation**:
- [install/vps.md](../docs/book/src/install/vps.md): Compose and Caddy
- [operate/backup-restore.md](../docs/book/src/operate/backup-restore.md)
- [operate/upgrade.md](../docs/book/src/operate/upgrade.md)
- [operate/monitoring.md](../docs/book/src/operate/monitoring.md)
- [operate/secret-rotation.md](../docs/book/src/operate/secret-rotation.md)
- [Task 001](task-001-leavo-v1-leave-management.md)

**External resources**:
- Amazon Lightsail pricing: https://aws.amazon.com/lightsail/pricing/
- Lightsail automatic snapshots: https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-configuring-automatic-snapshots.html
- Amazon SES pricing: https://aws.amazon.com/ses/pricing/
- SES production access: https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html
- AWS Budgets: https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html
- GitHub: syncing a fork: https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/working-with-forks/syncing-a-fork
- GitHub Actions in forked repositories: https://docs.github.com/en/actions/managing-workflow-runs-and-deployments/managing-workflow-runs/disabling-and-enabling-a-workflow
- release-please `cargo-workspace` plugin: https://github.com/googleapis/release-please/blob/main/docs/customizing.md
