# Implementation Plan: Deploy Leavo to Aktivolabs' AWS on Lightsail (under $20 a month)

**Branch**: `002-lightsail-deploy` | **Date**: 2026-12-18 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/002-lightsail-deploy/spec.md`
**Source task**: [future-tasks/task-002-deploy-aws-lightsail.md](../../future-tasks/task-002-deploy-aws-lightsail.md)

## Summary

Run Leavo for Aktivolabs' about 25 employees at `https://leavo.aktivolabs.com`:
- on **one Lightsail 2 GB Ubuntu server in Singapore**, in the company's AWS account
- with Docker Compose: Leavo, PostgreSQL, and Caddy for automatic HTTPS
- sending email through **Amazon SES**, with the Google Workspace relay as fallback
- with **daily snapshots** and **nightly dumps to S3**
- monitored by **Lightsail alarms and a Route 53 health check**
- with **AWS Budgets** keeping the total at about $13–15, under the $20 cap.

The code stays in the maintainer's public repository and is released under the **MIT licence**. The company runs a **fork in the `aktivolabs` org**, which builds its own signed image when a release tag is pushed.

Repository work comes first, test-first:
1. add the licence
2. fix the release workflow, which has never succeeded
3. let the image build run in either repository and lowercase the image name
4. stop upstream-only workflows running in the fork
5. point the update check and docs at the real repository
6. add a generic `deploy/lightsail/` kit (Caddy override, backup script and timer, post-deploy checks) with a public install guide.

Everything else is operator work in AWS, DNS and GitHub, following [quickstart.md](quickstart.md).

## Technical Context

**Language/Version**:
- Rust stable 1.83 or newer: one constant changes, plus its test
- Bash: the deploy kit scripts
- Python 3.12: pytest checks, standard library plus PyYAML
- YAML: GitHub Actions, Compose
- Caddyfile

**Primary Dependencies**:
- Existing Leavo image (feature 001)
- Docker Engine with the Compose plugin
- Caddy 2 (pinned minor version)
- `postgres:18`
- `amazon/aws-cli` v2 (pinned) and `alpine` for backups
- release-please-action v4, docker build-push, cosign, Trivy
- actionlint and shellcheck (new CI steps)

**Storage**:
- PostgreSQL 18 in the `pgdata` volume and uploads in the `uploads` volume, on the instance's 60 GB SSD
- backups in Lightsail snapshots and an S3 bucket (SSE-S3, 35-day expiry)

**Testing**:
- pytest in `scripts/tests` for the licence, release config, workflows, placeholders and `backup.sh` (with stubbed `docker` and `aws`)
- `cargo test` for the release URL
- actionlint and shellcheck
- a new `deploy-kit` CI job: `caddy validate` plus a local Compose smoke test with Caddy's internal CA and `verify.sh --insecure`
- manual infrastructure checks from quickstart: port scan, DKIM/SPF/DMARC headers, alarm triggers, restore drill

**Target Platform**:
- AWS Lightsail Linux/Unix instance, Ubuntu 24.04 LTS (amd64), ap-southeast-1a
- GitHub Actions and GHCR in both the upstream repository and the fork

**Project Type**: deployment and operations for the existing web application, plus small changes to repository, CI and documentation.

**Performance Goals**: no new targets. Feature 001's still apply, checked in production:
- dashboard p95 under 1.5 s during 09:00–18:00 SGT (SC-005)
- sign-in codes under 30 s (SC-004)
- restore under 1 hour (SC-006)
- a new release in production in under 1 hour of operator time (SC-008).

**Constraints**:
- **AWS total under $20 a month including tax** (FR-015)
- only ports 80 and 443 public; SSH only through Lightsail browser SSH
- no managed database, load balancer, CDN, container service, extra disk or second server
- maintenance only after 20:00 SGT or at weekends (FR-030)
- nothing company-specific in either repository
- the fork's `main` stays identical to upstream.

**Scale/Scope**: about 25 users, one organisation, `LEAVO_MODE=single`. Two repositories, one production server, about 14 AWS resources ([data-model.md](data-model.md) §3).

No NEEDS CLARIFICATION items remain. All are settled in [research.md](research.md) R1 to R20.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design.*

| # | Principle | Status | How this plan complies |
|---|-----------|--------|------------------------|
| I | PostgreSQL is the only runtime dependency | ✅ Pass | Leavo still needs only itself and Postgres. Caddy is an optional HTTPS front for operators, not a Leavo dependency. The backup tools run outside Leavo. Email is SMTP, as allowed. |
| II | One deployable, configured by environment | ✅ Pass | Same single image. **No environment variables are added or renamed.** `LEAVO_HOST` and `ACME_EMAIL` are read only by Caddy and the kit scripts. |
| III | Passwordless and abuse-resistant access | ✅ Pass | Unchanged. The override pins Compose's `default` network (`leavo-net`, `172.30.0.0/24`), which every service joins, and `LEAVO_TRUSTED_PROXIES` equals it, so sign-in rate limits see real client addresses. Tested by `test_deploy_kit.py` and the kit smoke test. |
| IV | Tenant isolation in two layers | ✅ N/A | No schema, query or endpoint changes. |
| V | Explainable balances | ✅ Pass | Keka balances enter through the existing import, which writes ledger entries. Restores bring back the ledger exactly as it was. |
| VI | Pure, tested domain rules | ✅ N/A | No domain rule changes. |
| VII | Data minimisation and privacy | ✅ Pass | Backups holding leave reasons and attachments go only to a private, encrypted bucket in the company account, kept 35 days (to be confirmed under PDPA). The server's key belongs to the write-only user `leavo-backup`, which can add copies but not read or delete them, and the bucket denies deletes to everyone (spec FR-020, Clarifications 2026-12-28). Snapshots are never shared or exported. Caddy keeps no access log; container logs are capped at 50 MB a service. Logs and failure emails never contain secrets. `/metrics` is blocked at the proxy. The update check sends nothing about the instance (existing behaviour). Only one named person, the operator, holds AWS access, with MFA. |
| VIII | Leave-only scope; settings, not special cases | ✅ Pass | The deploy kit is generic. Company values (host, sender, bucket, recipients) exist only in `.env` and `backup.env` on the server. |
| IX | Safe upgrades | ✅ Pass | The release pipeline is fixed so that the upgrade test (`upgrade_test.sh`, with its corrected `REGISTRY_IMAGE`) runs from the second release on. Server upgrades always take a `pre-upgrade` dump first, and rolling back restores it, because migrations only move forward. |
| X | Test-first (non-negotiable) | ✅ Pass | Every repository change has a failing test first ([research.md](research.md) R17). Infrastructure steps that can't be unit-tested have scripted checks (`verify.sh`) and manual acceptance steps in quickstart. |
| — | Development workflow | ✅ Pass | All repository changes go upstream by PR with CI green, plus the new actionlint, shellcheck and deploy-kit checks, with DCO sign-off. `/speckit-analyze` runs before implementation. The fork receives code only by syncing. |
| — | Additional constraints | ✅ Pass | Office time zone Asia/Singapore is set in Leavo. Dependencies are pinned, and Renovate keeps them current. The Caddy pin is found by Renovate's built-in `docker-compose` manager. The aws-cli pin is an annotated default in `backup.sh`, found by a new `customManagers` rule in `renovate.json` and tested by `test_renovate.py` (R13). |

**Result**: PASS. No violations, so Complexity Tracking is empty.

**Re-check after Phase 1 design**: PASS. The contracts add no Leavo environment variables (II). The network surface keeps the database and app private (VII). The server's backup key is write-only (FR-020) (VII). The kit has no company names (VIII).

## Project Structure

### Documentation (this feature)

```text
specs/002-lightsail-deploy/
├── plan.md                      # This file
├── research.md                  # Phase 0: decisions R1–R20
├── data-model.md                # Phase 1: repositories, releases, AWS resources, files, backups
├── quickstart.md                # Phase 1: operator walkthrough and acceptance checks
├── contracts/
│   ├── release-pipeline.md      # Workflow triggers, guards, image naming, release-please config
│   ├── network-surface.md       # Firewall, published ports, Caddy routes, verify.sh checks
│   └── server-env.md            # .env and backup.env keys, backup.sh CLI, systemd units
├── checklists/
│   ├── requirements.md          # From /speckit-specify
│   └── deploy.md                # Pre-implementation gate, 40 items, all resolved
└── tasks.md                     # From /speckit-tasks
```

### Source code (repository root)

```text
LICENSE                                   # NEW: MIT
Cargo.toml                                # [workspace.package] license = "MIT"; version marker for release-please
crates/*/Cargo.toml                       # license.workspace = true
crates/api/src/releases.rs                # LATEST_RELEASE_URL → saurabhkashyap259/Leavo (+ unit test)
web/package.json                          # "license": "MIT"
release-please-config.json                # simple release type + extra-files; cargo-workspace plugin removed
.github/workflows/
├── release.yml                           # upstream-guarded release-please; image job on release or v* tag; lowercase IMAGE
├── demo-reset.yml                        # upstream guard
├── docs.yml                              # upstream guard
└── ci.yml                                # PyYAML for pytest; new lint-tooling (actionlint, shellcheck) and deploy-kit jobs
docker-compose.yml                        # default image ghcr.io/saurabhkashyap259/leavo:0
renovate.json                             # + customManagers regex for `# renovate:` pins in deploy/lightsail/*.sh
deploy/lightsail/                         # NEW: generic Lightsail kit (no company names)
├── docker-compose.override.yml           # Caddy; default network named leavo-net with a pinned subnet; leavo port unpublished
├── Caddyfile                             # HTTPS proxy; /metrics 404; HTTP /readyz; 308 to HTTPS
├── backup.sh                             # pg_dump + uploads → S3, metric, failure email, exit codes 0/2/3/4/5; Renovate-annotated aws-cli pin
├── backup.env.example                    # keys only, no values (contracts/server-env.md)
├── iam-backup-policy.json                # PutObject, SendEmail (FromAddress), PutMetricData (namespace) only
├── verify.sh                             # post-deploy checks (contracts/network-surface.md)
├── leavo-backup.service
├── leavo-backup.timer
└── README.md
scripts/
├── ci/upgrade_test.sh                    # REGISTRY_IMAGE from the current repository
├── ci/lightsail_kit_smoke.sh             # NEW: local Compose + override + verify.sh --insecure; isolated network
├── ci/smoke.override.yml                 # NEW: test-only network name leavo-net-smoke-<id>, subnet 172.31.250.0/24
└── tests/
    ├── conftest.py                       # NEW: repo_root fixture, load_yaml helper
    ├── requirements.txt                  # NEW: pytest, pyyaml
    ├── test_licence.py                   # NEW
    ├── test_release_config.py            # NEW
    ├── test_workflows.py                 # NEW (guards allow-list, triggers, lowercase IMAGE, Trivy policy)
    ├── test_no_placeholders.py           # NEW (no leavo-hq in tracked files)
    ├── test_deploy_kit.py                # NEW (override, Caddyfile, no company names, upgrade doc safety steps)
    ├── test_verify_sh.py                 # NEW (stubbed curl/openssl/docker on PATH)
    ├── test_backup_sh.py                 # NEW (stubbed docker/aws/date on PATH)
    ├── test_backup_units.py              # NEW (systemd units, IAM policy)
    └── test_renovate.py                  # NEW (aws-cli pin annotated and matched)
docs/book/src/
├── install/lightsail.md                  # NEW: public guide (FR-026)
├── SUMMARY.md                            # link the new page
├── quickstart.md, install/*.md, operate/upgrade.md   # real repository and image paths
README.md                                 # real download URLs; Licence section
future-tasks/task-002-deploy-aws-lightsail.md         # status and decisions kept in step
```

**Structure decision**: There's no new application code. Repository changes are limited to the licence, release pipeline, one constant, documentation, and a self-contained `deploy/lightsail/` kit with its tests under `scripts/tests` and `scripts/ci`, matching how the project already tests tooling. Company-specific infrastructure lives only in AWS, DNS, the fork's settings and the server's `/opt/leavo`, set up by following [quickstart.md](quickstart.md).

## Delivery order and dependencies

| Step | Covers | Depends on | Who |
|------|--------|------------|-----|
| 1. Licence, release fix, workflow guards, update URL, placeholders: tests first, one upstream PR | US1, FR-001 to FR-007 | — | Maintainer |
| 2. Deploy kit with tests, the `deploy-kit` CI job, `install/lightsail.md` | FR-009, FR-010, FR-019 to FR-021, FR-025, FR-026 | — (parallel with 1) | Maintainer |
| 3. First upstream release `v0.1.0`, then the kit in the next release (`v0.1.1` or later) | US1, US2 | `v0.1.0`: step 1 merged. Kit release: step 2 merged | Maintainer |
| 4. Budget, SES identity and production-access request (**start on day 1**) | US3, FR-013 to FR-017 | AWS access, DNS admin | Operator, IT |
| 5. Private company copy, settings, tag push, private image and pull token | US1 | 3 (`v0.1.0`), org owner | Org owner, operator |
| 6. Lightsail instance, firewall, snapshots, alarms, DNS, hardening | US2, US5 | 4 | Operator, IT |
| 7. Deploy, `verify.sh`, port scan, setup wizard, end-to-end email check | US2 | 5 and 6; the kit release from step 3; SES approval or the relay fallback | Operator, HR admin |
| 8. Health check and SNS; S3 bucket, IAM, timer; failure test; missing-copy alarm; restore drill (both routes) | US4, US5 | 7 | Operator |
| 9. Pilot import and three-week pilot, measuring SC-004 and SC-005; full rollout; first-bill check; SC-010 at quarter end | US7, US3 | 8 (restore drill passed) | HR, operator |
| 10. Ongoing: release sync and upgrade routine; quarterly restore drill; yearly key rotation; access review when someone leaves | US6 | 9 | Operator, backup admin |

## Cost check (FR-015, SC-001)

| Item | Monthly |
|------|--------:|
| Lightsail 2 GB, ap-southeast-1 | $12.00 |
| Automatic snapshots, 7 kept | $0.50–2.00 |
| S3 backups | < $0.10 |
| SES | about $0.10 |
| Route 53 HTTP health check | $0–0.75 |
| CloudWatch alarms (2), one custom metric, SNS email (2 topics), Budgets, Anomaly Detection | $0 (free tier) |
| Quarterly restore drill, ≤ 8 h of a 2 GB instance | ≈ $0.04 a month averaged (≈ $0.13 a drill) |
| **Total** | **about $12.75–15.05** (about $13.90–16.40 with 9% GST) |

The cap is judged on the invoice after tax, counting resources tagged `project=leavo` plus SES in Singapore (FR-015). Budget alerts trigger no automatic action; the operator responds within 2 working days (FR-016a). Moving to the 1 GB plan is considered if the forecast is above $18 for two months running.

## Complexity Tracking

No constitution violations, so nothing to record.
