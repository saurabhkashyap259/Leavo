---

description: "Task list for deploying Leavo to Aktivolabs' AWS on Lightsail"
---

# Tasks: Deploy Leavo to Aktivolabs' AWS on Lightsail (under $20 a month)

**Input**: Design documents from `specs/002-lightsail-deploy/`
**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: MANDATORY under constitution Principle X (Test-First). In every phase, the test tasks come first. Run them and **watch them fail for the expected reason** before starting the implementation tasks that make them pass. Infrastructure that can't be unit-tested is accepted with scripted checks (`verify.sh`) and the manual checks in [quickstart.md](quickstart.md). Each of those manual checks is also written down *before* the change it checks.

**Organization**: Tasks are grouped by user story. Repository tasks (code, tests, docs) are done by the **maintainer** through upstream PRs to `saurabhkashyap259/Leavo`. Infrastructure tasks are done by the **operator** in AWS, DNS, the `aktivolabs` fork and the server's `/opt/leavo`, and their results are recorded in [task-002](../../future-tasks/task-002-deploy-aws-lightsail.md) under **Notes**.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on an unfinished task)
- **[Story]**: the user story the task belongs to (US1–US7)
- **Run tests with**: `python3 -m pytest -q scripts/tests` (pytest and PyYAML), `cargo test -p leavo-api releases`, `shellcheck deploy/lightsail/*.sh scripts/ci/*.sh`, `actionlint`

## Path conventions

The repository root holds `crates/`, `web/`, `scripts/`, `docs/book/src/`, `.github/workflows/`, and the new `deploy/lightsail/`. Server paths are under `/opt/leavo/` on `leavo-prod`.

---

## Phase 1: Setup (shared tooling)

**Purpose**: let the new tests and linters run locally and in CI before any of them are written.

- [X] T001 Add PyYAML to the pytest step in `.github/workflows/ci.yml › rust`: `python3 -m pip install --quiet pytest pyyaml`. Add a `scripts/tests/requirements.txt` listing `pytest` and `pyyaml` for local runs.
- [X] T002 [P] Create the empty kit folder `deploy/lightsail/` with a `.gitkeep`, and `scripts/tests/conftest.py`. The conftest provides a `repo_root` fixture (`Path(__file__).resolve().parents[2]`) and a `load_yaml(path)` helper used by the new tests.
- [X] T003 [P] Add a `lint-tooling` job to `.github/workflows/ci.yml` running `actionlint` (pinned `rhysd/actionlint` release) and `shellcheck` (Ubuntu package) on `.github/workflows/*.yml`, `deploy/lightsail/*.sh` and `scripts/ci/*.sh`. Fix any findings in the existing workflows and scripts so the job passes on `main` today.

**Checkpoint**: `python3 -m pytest -q scripts/tests` and the `lint-tooling` job are green with no new tests yet.

---

## Phase 2: Foundational (blocking prerequisites)

**Purpose**: the long-lead and access steps that block every infrastructure story. Start them on **day 1**, in parallel with US1.

**⚠️ CRITICAL**: no AWS resource for US2–US5 is created until T004–T006 are done.

- [ ] T004 Name the operator and the **backup admin** (FR-010a). **Changed 2026-12-23** (spec Clarifications): no new IAM users. The operator's existing IAM user is the only AWS login, and the backup admin gets none. For that user:
  - confirm **MFA** is on for console sign-in, and that nobody uses the root user
  - have an AWS admin add S3 on `aktivolabs-leavo-backups`, Route 53 health checks, CloudWatch, SNS and Budgets to what it already has (Lightsail and SES; today it is denied SNS, Route 53 and the tagging API)
  - ~~create a **second access key** for the server (T059)~~ superseded 2026-12-28: the server uses its own write-only user `leavo-backup` (T059)
  - deactivate any key that has ever been pasted into a chat, email or ticket, and the operator's second key once the server no longer uses it
  - record both names in the runbook (T090).

  **Outcome (2026-12-28), still open:** the AWS admin gave the operator's user read-only access to the backup bucket, plus SNS, CloudWatch and Route 53 access, and created `leavo-backup` (T059). The account turned out to be the company's main account, which also holds client data (spec Clarifications 2026-12-28). Still to do: MFA on the operator's user; deactivate the pasted key and the second key; the budget (T045).
- [ ] T005 [P] Create the password-manager vault **"Leavo production"**, readable only by the operator and the backup admin (FR-011). It will hold every secret listed in `contracts/server-env.md`.
- [X] T006 [P] **SES, ap-southeast-1** (FR-013, FR-014; quickstart B): create the domain identity `aktivolabs.com` with Easy DKIM and the custom MAIL FROM `ses-bounce.aktivolabs.com`. Send the DKIM CNAMEs, the MAIL FROM MX and the SPF TXT records to the DNS admin. Leave the root SPF record unchanged (FR-014a). **Submit the production-access request the same day.** Tag `project=leavo`.

  **Outcome (2026-12-22):** domain identity `aktivolabs.com` created with Easy DKIM (RSA 2048) and MAIL FROM `ses-bounce.aktivolabs.com` (on MX failure: use the default), tagged `project=leavo`. The DNS admin added the 3 DKIM CNAMEs and the `ses-bounce` MX and SPF TXT; the root SPF, MX and DMARC records are unchanged. SES shows DKIM `SUCCESS`, MAIL FROM `SUCCESS` and the identity verified for sending. The production-access request went in the same day (transactional, about 25 internal recipients, account-level suppression of bounces and complaints on); review is **pending**, and until it passes the account stays in the sandbox (verified recipients only, 200 a day). The `aktivolabs.com` zone is in Route 53, but not in Leavo's AWS account. Note: T036 and T037 were done before T004 and T005, against the order above; nothing they created depends on those tasks, and the SSH key stays undownloaded until the vault exists.
- [ ] T007 [P] Get sign-off on the open assumptions in `spec.md › Assumptions`, and record each answer in task-002 Notes:
  - the MIT copyright holder (the owner): this blocks T020
  - 35-day retention under PDPA (HR or legal): this blocks T058
  - ~~a public company image (IT): this blocks T024.~~ Superseded 2026-12-21: the company copy and its image are private.

**Checkpoint**: the operator's IAM user has MFA and the permissions above, the vault exists, the SES identity is pending verification and production access has been requested.

---

## Phase 3: User Story 1 – Company-owned, licensed release (Priority: P1) 🎯 MVP

**Goal**: an MIT-licensed upstream release `v0.1.0`, plus a signed, scanned company build `ghcr.io/aktivolabs/leavo:0.1.0` produced by the `aktivolabs` fork.

**Independent test**: push `v0.1.0` to the fork. `ghcr.io/aktivolabs/leavo:0.1.0`, `:0.1` and `:0` appear for amd64 and arm64, `cosign verify` passes with the fork's release identity, and no `release-please`, `demo-reset` or `docs` run starts in the fork. No server is needed.

### Tests for User Story 1 (write first, confirm they FAIL) ⚠️

- [X] T008 [P] [US1] Write `scripts/tests/test_licence.py` (FR-001; research R6):
  - `LICENSE` exists, starts with `MIT License`, and contains `Copyright (c) 2026 Saurabh Kashyap`
  - the root `Cargo.toml` `[workspace.package]` has `license = "MIT"`
  - every `crates/*/Cargo.toml` has `license.workspace = true`
  - `web/package.json` has `"license": "MIT"`
  - `README.md` has a `## Licence` section naming MIT.
- [X] T009 [P] [US1] Write `scripts/tests/test_release_config.py` (FR-002; research R1; contracts/release-pipeline.md):
  - in `release-please-config.json`, there's no `cargo-workspace` plugin and the release type is `simple`
  - `extra-files` contains a `generic` entry for `Cargo.toml` and a `json` entry for `web/package.json` with `jsonpath` `$.version`
  - the root `Cargo.toml` workspace `version = "…"` line ends with `# x-release-please-version`
  - `.release-please-manifest.json` is `{".": "0.1.0"}`.
- [X] T010 [P] [US1] Write `scripts/tests/test_workflows.py` (FR-003, FR-004, FR-005; research R2–R4). Define `UPSTREAM = "saurabhkashyap259/Leavo"` and `ALLOW = {("ci.yml", "*"), ("release.yml", "image")}`. Then assert:
  - every job in every `.github/workflows/*.yml` that isn't in `ALLOW` has an `if:` containing `github.repository == 'saurabhkashyap259/Leavo'`
  - `release.yml` triggers on `push: tags: ['v*']` as well as on `main`
  - `release.yml › image` runs when `needs.release-please.outputs.release_created == 'true'` **or** `startsWith(github.ref, 'refs/tags/v')`, and doesn't fail when `release-please` is skipped
  - the image job sets `IMAGE` from `github.repository` lowercased (for example `${GITHUB_REPOSITORY,,}`) before any cosign or Trivy step
  - the Trivy step uses `severity: CRITICAL`, `ignore-unfixed: true` and `exit-code: 1`.
- [X] T011 [P] [US1] Write `scripts/tests/test_no_placeholders.py` (research R5): `git ls-files`, excluding `CHANGELOG.md` and `specs/001-*`, contains no `leavo-hq`. `docker-compose.yml` defaults to `ghcr.io/saurabhkashyap259/leavo:0`. `scripts/ci/upgrade_test.sh` takes `REGISTRY_IMAGE` from the repository, not from a hard-coded org.
- [X] T012 [P] [US1] Add a unit test `latest_release_url_points_at_upstream` in `crates/api/src/releases.rs` (FR-007): it asserts that `LATEST_RELEASE_URL == "https://api.github.com/repos/saurabhkashyap259/Leavo/releases/latest"`.
- [X] T013 [US1] Run `python3 -m pytest -q scripts/tests` and `cargo test -p leavo-api releases`. Confirm that T008–T012 fail for the expected reasons: no LICENSE, the cargo-workspace plugin, missing guards, `leavo-hq` found, and the wrong URL. Record the failing output in the PR description.

### Implementation for User Story 1

- [X] T014 [P] [US1] Add the MIT `LICENSE` at the repository root with `Copyright (c) 2026 Saurabh Kashyap`. Set `license = "MIT"` in the root `Cargo.toml` `[workspace.package]`, `license.workspace = true` in each `crates/*/Cargo.toml`, and `"license": "MIT"` in `web/package.json`. Add a `## Licence` section to `README.md`. This makes T008 pass.
- [X] T015 [P] [US1] Rewrite `release-please-config.json` to use `release-type: simple` with `extra-files` (generic `Cargo.toml`; json `web/package.json` `$.version`), and remove the cargo-workspace plugin. Add `# x-release-please-version` to the workspace version line in `Cargo.toml`. Keep `.release-please-manifest.json` at `0.1.0`. This makes T009 pass.
- [X] T016 [US1] Edit `.github/workflows/release.yml` (contracts/release-pipeline.md):
  - add the `push: tags: ['v*']` trigger
  - guard `release-please` with the upstream condition
  - make `image` run on `release_created` or a `v*` tag, using `if: always() && (…)` so a skipped `release-please` doesn't block it
  - compute `IMAGE=ghcr.io/${GITHUB_REPOSITORY,,}` in a step and use it in the build, cosign and Trivy steps
  - when it's a tag push, take the version from `github.ref_name`
  - attach `docker-compose.yml` and `.env.example` to the release only in the upstream repository.

  This makes the release.yml parts of T010 pass.
- [X] T017 [P] [US1] Add the upstream guard `if: github.repository == 'saurabhkashyap259/Leavo'` to every job in `.github/workflows/demo-reset.yml` and `.github/workflows/docs.yml`. This makes the rest of T010 pass.
- [X] T018 [P] [US1] Set `LATEST_RELEASE_URL` in `crates/api/src/releases.rs` to the upstream URL, so T012 passes.
- [X] T019 [P] [US1] Replace every `leavo-hq` reference so T011 passes:
  - `docker-compose.yml`: the default `${LEAVO_IMAGE:-ghcr.io/saurabhkashyap259/leavo:0}`
  - `README.md` download URLs
  - `docs/book/src/quickstart.md`, `docs/book/src/install/*.md` and `docs/book/src/operate/upgrade.md`
  - `scripts/ci/upgrade_test.sh`: set `REGISTRY_IMAGE="ghcr.io/${GITHUB_REPOSITORY:-saurabhkashyap259/Leavo}"`, lowercased. Make sure it still logs `no previous release yet; skipping` and exits 0 when there's no release.
- [X] T020 [US1] Run the full suite: pytest, `cargo test --workspace`, `actionlint` and `shellcheck`. Everything passes. Open **one upstream PR** with T008–T019, signed off with DCO, and merge it once CI is green (quickstart A.1). This needs the copyright sign-off from T007.
- [X] T021 [US1] Merge the release PR that release-please opens. Check the **first-release gate**, FR-002a (quickstart A.2 and A.7):
  - the GitHub release `v0.1.0` has `docker-compose.yml` and `.env.example`
  - `ghcr.io/saurabhkashyap259/leavo:0.1.0`, `:0.1` and `:0` exist, and `docker buildx imagetools inspect` lists linux/amd64 and linux/arm64
  - Trivy passed
  - the `upgrade-test` log says `no previous release yet; skipping`.

  If anything fails, fix it upstream and re-run before going on.

  **Outcome (2026-12-19):** `v0.1.0` was tagged, but its image job failed before building: `aquasecurity/trivy-action@0.28.0` no longer resolves (the action's tags are now `v`-prefixed). No image or files were published, and the tag's workflow can't be fixed, so the fix (trivy-action pinned by commit SHA) ships as **v0.1.1**. Run this gate, and T022–T025, against `v0.1.1`.

  Then remove `"release-as": "0.1.0"` from `release-please-config.json` in a small upstream PR. The manifest already says 0.1.0, so the pin was only needed for this first release; left in, every later release would be 0.1.0 again.

  **Outcome (2026-12-20), gate passed on `v0.1.1`:**
  - the images `0.1.1`, `0.1` and `0` are one digest, built for linux/amd64 and linux/arm64, and signed
  - both Trivy steps passed
  - `upgrade-test` logged that v0.1.0 has no published image, then `no previous release yet; skipping`.

  One defect: GitHub renamed the uploaded `.env.example` to `default.env.example`, so the documented download URL returned 404. The workflow now uploads it as `env.example`, the docs download that name, and `env.example` was added to `v0.1.1` by hand.
- [ ] T022 [US1] (FR-006, FR-006a) The org owner creates the company copy of `saurabhkashyap259/Leavo` in `aktivolabs` (quickstart A.3). Because the company wants it private, this is a **private copy**, not a GitHub fork: `gh repo create Aktivolabs/Leavo --private`, then push upstream's `main`. In the copy:
  - enable Actions and set workflow permissions to read and write
  - leave scheduled workflows off
  - add a **branch ruleset** on `main` (no force-push, no deletion)
  - add a **tag ruleset** on `v*` (creation only by admins, no updates or deletions; FR-006a)
  - make only the operator and the backup admin repository admins.

  **Outcome (2026-12-21):** a public fork was made first, but GitHub doesn't allow a fork of a public repository to be private, so it was deleted and `Aktivolabs/Leavo` was created as a private copy. Workflow permissions are read and write, and scheduled jobs skip themselves (they're limited to upstream). Rulesets: `main` can't be force-pushed or deleted; `v*` tags can be created only by repository admins and can't be updated or deleted by anyone. Still open: making only the operator and the backup admin repository admins.
- [X] T023 [US1] Push the tag to the fork (quickstart A.4): `git remote add company https://github.com/Aktivolabs/Leavo.git && git fetch origin --tags && git push company v0.1.2` (v0.1.0 has no image; see T021). Confirm that `git ls-remote` shows the same commit for the tag in both repositories.

  **Outcome (2026-12-21):** pushed `main` and `v0.1.2`; both repositories show `b8d9894` for each. The tag is lightweight, so compare `refs/tags/v0.1.2*`, not `^{}` (which prints nothing for a lightweight tag).

  **Outcome (2026-12-21), `v0.1.3`:** after the gate fix shipped in v0.1.3, `main` was fast-forwarded to `1edabcd` in the copy and `v0.1.3` pushed; both repositories show `1edabcd` for the tag. This is the release to deploy (see T024).
- [ ] T024 [US1] After the fork's `release` run (quickstart A.5 and A.6; FR-004, FR-004a):
  - check the run's log: `Block on unfixed CRITICAL findings (FR-004)` passed, and `Upload the scan to code scanning (public repositories)` was skipped
  - check that `ghcr.io/aktivolabs/leavo:0.1.3`, `:0.1` and `:0` exist for both architectures
  - keep the package **private**, check it's linked to the copy, and create the server's read-only pull token (classic, `read:packages` only, ideally from a bot account in the org) in the vault
  - run `cosign verify ghcr.io/aktivolabs/leavo:0.1.3 --certificate-identity-regexp '^https://github.com/Aktivolabs/Leavo/\.github/workflows/release\.yml@refs/tags/v' --certificate-oidc-issuer https://token.actions.githubusercontent.com`
  - confirm that no `release-please`, `demo-reset` or `docs` run exists in the fork's Actions tab.

  **Outcome (2026-12-21), first company build of `v0.1.2`:** the image was built (2 h 13 min on the private runner, with no cache), pushed and signed, but the run then failed: uploading the Trivy report needs code scanning, which is off in a private repository without the paid add-on. That failure skipped the CRITICAL gate, so this image has **not** passed FR-004. The gate now runs before the upload, and the upload runs only in public repositories. Before deploying, either scan this image's digest with Trivy (`--severity CRITICAL --ignore-unfixed --exit-code 1`) or use the next release, built with the fix. The next release is `v0.1.3`; its company build is the one to check above.

  **Outcome (2026-12-21), company build of `v0.1.3`:** the run passed in 2 h 18 min (the build step 2 h 17 min). From its log:
  - `0.1.3`, `0.1`, `0` and `latest` were pushed as one digest, `sha256:b85fe605…69473fea3`, built for linux/amd64 and linux/arm64
  - the image was signed (Rekor entry 4527720364)
  - the CRITICAL gate ran and passed: 0 unfixed CRITICAL findings (Debian 12.15). The code-scanning upload was skipped, as intended in a private repository
  - the operator files weren't attached; that step runs only upstream, and the install docs download them from the upstream release.

  This is the first company image that has passed FR-004.

  **Outcome (2026-12-21), checks with a `read:packages` token:**
  - the package `ghcr.io/aktivolabs/leavo` is **private** and linked to `Aktivolabs/Leavo`
  - `0.1.3`, `0.1`, `0` and `latest` are one digest, `sha256:b85fe6055721…`, listing linux/amd64 and linux/arm64 (`docker buildx imagetools inspect`)
  - `cosign verify` (cosign v2.6.1, the identity regexp above) passed: subject `https://github.com/Aktivolabs/Leavo/.github/workflows/release.yml@refs/tags/v0.1.3`, commit `1edabcd`
  - the Actions tab has no `demo-reset` run; the one `docs` run and the `release-please` job in all five `release` runs skipped themselves.

  Still open: the server's read-only pull token (classic, `read:packages` only, ideally from a bot account) in the vault. The work account's gh token now has `read:packages`, but it also has `repo` and `workflow`, so don't use it on the server.
- [X] T025 [US1] Smoke-test the company build with no server: on a laptop, run `IMAGE=ghcr.io/aktivolabs/leavo:0.1.3 scripts/ci/install_smoke.sh` (after `docker login ghcr.io` with a `read:packages` token, since the package is private) and get a pass. Record the result in task-002 Notes.

  **Outcome (2026-12-21):** passed. `docker compose up` to a signed-in admin took 13 s (limit 5 minutes) with `ghcr.io/aktivolabs/leavo:0.1.3` (`sha256:b85fe6055721…`, run as linux/arm64 on an Apple-silicon laptop). The script reads `IMAGE`, not `LEAVO_IMAGE`. The image was pulled beforehand with a `read:packages` login, and the stack and its volumes were removed afterwards. Mailpit's host port was moved to 18025 (with `INSTALL_MAILPIT_URL=http://localhost:18025`) because another Mailpit already held 8025 on the laptop.

**Checkpoint**: US1 is complete. A licensed, signed, scanned company build exists, and the pipeline is protected by tests.

---

## Phase 4: User Story 2 – Employees use Leavo at a company address (Priority: P1)

**Goal**: Leavo runs on `leavo-prod` in ap-southeast-1 at `https://leavo.aktivolabs.com`. Only ports 80 and 443 are open, and employees sign in with emailed codes.

**Independent test**: an @aktivolabs.com employee opens `https://leavo.aktivolabs.com` on a phone and on a laptop, signs in with an emailed code, and submits a request. The approver gets the email and approves it. `verify.sh` passes and an outside `nmap` shows only 80 and 443 open, with 22 filtered.

### Tests for User Story 2 (write first, confirm they FAIL) ⚠️

- [X] T026 [P] [US2] Write `scripts/tests/test_deploy_kit.py` (contracts/network-surface.md; FR-010, FR-012a, FR-026):
  - `deploy/lightsail/docker-compose.override.yml` resets `leavo` ports (`!reset []`), publishes nothing for `db`, and publishes only `80:80` and `443:443` for `caddy`
  - it pins Compose's **`default`** network: `networks: default: name: leavo-net, ipam: config: [{subnet: 172.30.0.0/24}]`; it declares no other network and no service-level `networks:`, so `leavo`, `db` and `caddy` all join that one network (H1; constitution III)
  - the subnet equals the `LEAVO_TRUSTED_PROXIES` example in `deploy/lightsail/README.md`
  - it pins `caddy` to an exact version tag, not `latest` or `2`
  - `deploy/lightsail/Caddyfile` contains no `log` directive
  - it returns `404` for `/metrics`, proxies HTTP `/readyz` to `leavo:8080`, and redirects every other HTTP path with `308` to `https://{$LEAVO_HOST}{uri}`
  - no file in `deploy/lightsail/` contains `aktivolabs` (the kit is generic).
- [X] T027 [P] [US2] Write `scripts/tests/test_verify_sh.py`. Put stub `curl`, `openssl` and `docker` executables on `PATH` that return canned responses. Assert that `deploy/lightsail/verify.sh`:
  - prints `PASS <name>` for checks 1–7 in contracts/network-surface.md and exits 0 when every stub returns a good result
  - prints `FAIL metrics: …` and exits non-zero when `/metrics` returns 200
  - fails `ports` when `docker compose ps --format json` shows `8080` or `5432` published
  - fails `version` when the running version doesn't match `LEAVO_IMAGE`
  - skips the certificate check with `--insecure`
  - never prints values from `.env`.
- [X] T028 [P] [US2] Write `scripts/ci/lightsail_kit_smoke.sh` (research R17). It starts `docker-compose.yml` plus `deploy/lightsail/docker-compose.override.yml` with `LEAVO_HOST=localhost` and Caddy's internal CA, waits for readiness, and runs `deploy/lightsail/verify.sh --insecure --host localhost --ip 127.0.0.1`. Isolation: a fixed network `name:` is used exactly as written, whatever the project is called. So the script adds a third, test-only file, `scripts/ci/smoke.override.yml`:
  - it renames the network to `leavo-net-smoke-${SMOKE_ID}` (where `SMOKE_ID` is `GITHUB_RUN_ID`, or `$$` locally) with subnet `172.31.250.0/24`
  - it sets `LEAVO_TRUSTED_PROXIES=172.31.250.0/24` for `leavo`
  - before starting, the script exits with a clear message if that subnet is already used by another network (`docker network inspect $(docker network ls -q)`), rather than joining or disturbing it.

  The script then checks that `docker network inspect leavo-net-smoke-${SMOKE_ID}` lists the `leavo`, `db` and `caddy` containers with addresses inside `172.31.250.0/24`. Finally it tears down with `docker compose -p "$COMPOSE_PROJECT_NAME" down -v`. It uses a unique `COMPOSE_PROJECT_NAME`, and it only stops and removes the containers, volumes and network this run created.
- [X] T029 [US2] Add a `deploy-kit` job to `.github/workflows/ci.yml`:
  - `docker run --rm -e LEAVO_HOST=example.test -v $PWD/deploy/lightsail/Caddyfile:/etc/caddy/Caddyfile caddy:<pin> caddy validate --config /etc/caddy/Caddyfile`
  - fail if `grep -E '^\s*log\b' deploy/lightsail/Caddyfile` matches
  - then `scripts/ci/lightsail_kit_smoke.sh`.

  Run T026, T027 and the job locally. Confirm they **fail**, because the kit files don't exist yet.

### Implementation for User Story 2

- [X] T030 [P] [US2] Create `deploy/lightsail/docker-compose.override.yml` as T026 describes:
  - a `caddy` service (pinned image; volumes `caddy-data` and `caddy-config`; `LEAVO_HOST` and `ACME_EMAIL` from `.env`; `depends_on: leavo`)
  - `leavo` with `ports: !reset []`
  - the `default` network renamed to `leavo-net`, with subnet `172.30.0.0/24`, and no extra networks, so every service shares it and `LEAVO_TRUSTED_PROXIES=172.30.0.0/24` matches Caddy's address.
- [X] T031 [P] [US2] Create `deploy/lightsail/Caddyfile` as in contracts/network-surface.md:
  - `{$LEAVO_HOST}` proxies to `leavo:8080` with `encode zstd gzip`
  - `/metrics` returns 404
  - `http://{$LEAVO_HOST}, http://` serves `/readyz` from `leavo:8080` and redirects everything else with 308 to `https://{$LEAVO_HOST}{uri}`
  - `email {$ACME_EMAIL}` for ACME
  - no `log` directive.

  T026 and the `caddy validate` step now pass.
- [X] T032 [P] [US2] Create `deploy/lightsail/verify.sh` (bash, `set -euo pipefail`):
  - options `--host`, `--ip` and `--insecure`
  - reads `LEAVO_HOST` and `LEAVO_IMAGE` from `.env` without echoing other keys
  - runs checks 1–7 in contract order, prints `PASS`/`FAIL` lines, and exits 0 only if all pass.

  It must be shellcheck-clean. T027 now passes.
- [X] T033 [US2] Run `scripts/ci/lightsail_kit_smoke.sh` and the `deploy-kit` job until green. Add the `.env` keys from contracts/server-env.md that the kit needs (`LEAVO_HOST`, `ACME_EMAIL`, `LEAVO_TRUSTED_PROXIES=172.30.0.0/24`) as commented examples in `deploy/lightsail/README.md`, **not** in `.env.example`. No new Leavo variables are added (constitution II).
- [X] T034 [P] [US2] Write the generic guide `docs/book/src/install/lightsail.md` (FR-026; no company names): instance size, firewall, static IP, DNS, hardening, kit install, `verify.sh`, email options, backups, monitoring and upgrade. Link it from `docs/book/src/SUMMARY.md`, and point to it from `deploy/lightsail/README.md`. Build the docs with `mdbook build docs/book` without errors.
- [X] T035 [US2] Merge the kit, the CI job and the docs upstream in a PR with CI green. Then cut `v0.1.1` (or ship with the next release) so the kit ships in a tagged release. Push the tag to the fork and repeat T023–T024 for it.

  **Outcome (2026-12-21):** the kit, the `deploy-kit` job and the docs merged in PR #2 (`337a081`) and are in every tag from `v0.1.0`; `v0.1.1` was the first release with a published image. The company copy has `v0.1.2` and `v0.1.3`; checking its image continues in T024.
- [ ] T036 [US2] **Lightsail** (quickstart C; FR-008, FR-010; data-model): create `leavo-prod` with Ubuntu 24.04, 2 GB, in ap-southeast-1a, tagged `project=leavo`. Attach a static IP. Firewall, for IPv4 and IPv6: 80 and 443 from anywhere, 22 **restricted to Lightsail browser SSH**, nothing else. Store the default key pair in the vault and label it as for emergencies only (FR-010b).

  **Outcome (2026-12-22), created; key pair still to do:** `leavo-prod` is running in ap-southeast-1a on `ubuntu_24_04` with plan `small_3_0` (dual-stack), tagged `project=leavo` and `env=prod`. Static IP `leavo-prod-ip` is allocated and attached (Lightsail static IPs can't be tagged). Firewall: 80 and 443 open to `0.0.0.0/0` and `::/0`; 22 open only to the `lightsail-connect` alias, with no IPv4 or IPv6 ranges; nothing else. The 2 GB plan now costs **$12.00 a month**, not the $11.77 researched; the cost tables in plan.md, research.md and data-model.md are updated and stay under the cap. The instance uses `LightsailDefaultKeyPair`, which wasn't downloaded: it goes into the vault once T005 is done. The static IP is not recorded here; take it from the Lightsail console for T038.
- [X] T037 [US2] **Hardening** on the server (research R14; FR-012):
  - install Docker Engine and the Compose plugin
  - `/etc/docker/daemon.json` with `json-file`, `max-size 10m`, `max-file 5`, then restart Docker
  - `unattended-upgrades` with `Automatic-Reboot "true"` and `Automatic-Reboot-Time "19:00"` (UTC, which is 03:00 SGT)
  - a 1 GB swap file
  - timezone left at UTC.

  Check with `unattended-upgrade --dry-run` and `docker info | grep -i log`.

  **Outcome (2026-12-22):** done over SSH from the operator's laptop, using a short-lived key from `get-instance-access-details` and port 22 opened to that one IP only for the run, then closed again (22 is back to `lightsail-connect` only; checked). Docker 29.10.2 and Compose v5.8.1 from Docker's apt repository, running and enabled; `docker info` shows the `json-file` driver, and `daemon.json` sets `max-size 10m`, `max-file 5`. `unattended-upgrades` is active with daily runs and `Automatic-Reboot-Time "19:00"`; `--dry-run` works and finds pending security updates. 1 GB `/swapfile` in fstab, swappiness 10. Time zone UTC. 1.4 GB of 1.9 GB memory available, disk 7% used, only SSH listening; no reboot needed.
- [X] T038 [US2] **DNS** (FR-009): ask the DNS admin for `leavo.aktivolabs.com A <static IP>` (TTL 300), and for the SES records from T006 if they aren't done yet. Confirm with `dig +short leavo.aktivolabs.com`.

  **Outcome (2026-12-22):** the DNS admin added `leavo.aktivolabs.com` A (TTL 300) together with the T006 records, in one request. It resolves to the static IP of `leavo-prod-ip`, both from public resolvers and from the zone's Route 53 name server. Lightsail doesn't keep the server's IPv6 address fixed, so there's deliberately no AAAA record.
- [ ] T039 [US2] **Email path** (FR-013, FR-014, FR-014b):
  - if SES production access is granted, put the SES SMTP credentials in `.env` and the vault
  - if granted, the SMTP password is derived from the server access key (T059) with AWS's SMTP-password conversion for ap-southeast-1; there's no separate SMTP IAM user (Clarifications 2026-12-23)
  - if not, configure the Google Workspace relay (`smtp-relay.gmail.com:587`, restricted by the static IP), sending from the team mailbox.

  Record which path is live in task-002 Notes.

  **Outcome (2026-12-24), QA, still open:** SES is live in the sandbox. The SMTP password is derived from a new second access key of the operator's IAM user, created for the server; the key is in `/opt/leavo/backup.env` and its derived credentials in `.env`, both root-only, and both still to be copied into the vault (T005). A test message through `email-smtp.ap-southeast-1.amazonaws.com:465` was accepted. In the sandbox SES delivers to any address on a verified domain, so every aktivolabs.com address gets mail (200 a day, 1 a second); outside addresses don't. Production access is still under review; once granted, nothing on the server changes.

  **Update (2026-12-28):** the SMTP password is now derived from the `leavo-backup` key (T059), and an SMTP login with it succeeded.

  **Update (2026-12-29):** AWS granted SES production access in ap-southeast-1 (50,000 messages a day, 14 a second) and moved the account out of the sandbox. Leavo already sends through SES there, so nothing on the server changed. Bounces and complaints go by default to the sender address, the team mailbox. Still to do: the DKIM and SPF check on a real message (T042).
- [ ] T040 [US2] **Deploy** (quickstart D; FR-008, FR-009):
  - put `docker-compose.yml`, the kit from the release and `.env` into `/opt/leavo` (`.env` mode 600, owned by root)
  - set `LEAVO_IMAGE=ghcr.io/aktivolabs/leavo:<exact version>`, `LEAVO_BASE_URL=https://leavo.aktivolabs.com`, `EMAIL_FROM=Leavo <team mailbox>` (the address is in the vault) and the remaining keys from contracts/server-env.md, with secrets generated on the server and copied to the vault
  - run `docker compose up -d`; `leavo serve` applies migrations on start (constitution IX), so wait for `/readyz` to say `ready`
  - `./verify.sh` prints 8 × PASS.

  **Outcome (2026-12-24), QA deploy, still open:** the v0.1.3 kit and `.env` are in `/opt/leavo` (`.env` mode 600, root), installed over SSH with a short-lived key and port 22 opened to one IP for the session, then closed again (checked). For QA, `LEAVO_IMAGE` is the public upstream `ghcr.io/saurabhkashyap259/leavo:0.1.3`, the same code as the company build; switch to `ghcr.io/aktivolabs/leavo:<version>` once T024's pull token exists. Secrets were generated for the deploy and are only on the server until the vault exists. `verify.sh` printed 7 × PASS; from outside, `/readyz` answers 200 with a valid Let's Encrypt certificate and `/metrics` returns 404. Still to do: the company image, the vault copy, and T041's full `nmap` scan. No backups run yet (US4), so QA data is disposable.

  **Update (2026-12-29), still open:**
  - The fixed Caddyfile (plain HTTP answers `/readyz` by host name too) and the 8-check `verify.sh` are on the server. Both were copied over SSH, with port 22 open to one IP for the session.
  - The previous copies are kept as `*.bak-20261229T154321Z` in `/opt/leavo`.
  - Caddy was reloaded in place, with no restart and no downtime. `verify.sh` printed 8 × PASS.
  - From outside, `http://HOST/readyz` and `https://HOST/readyz` answer 200 and `http://HOST/` redirects with 308. The readiness alarm stayed OK.
  - Port 22 is back to `lightsail-connect` only (checked).
- [ ] T041 [US2] **Outside checks** (SC-007): from a laptop on a non-AWS network, run `nmap -Pn -p- <static IP>`. Only 80 and 443 are open, 22 is filtered, and nothing else answers. Check `https://leavo.aktivolabs.com/metrics` returns 404 and the certificate is valid. Record the output in task-002 Notes.
- [ ] T042 [US2] **First-time setup** (FR-027; quickstart D):
  - run `docker compose exec leavo leavo setup-token` and give the token to the HR admin, who completes the wizard: organisation Aktivolabs, domain `aktivolabs.com`, time zone Asia/Singapore, the Head of HR as first admin, and HR's confirmed policies and holidays
  - send a test sign-in to two employees on a phone and on a laptop
  - submit a request and have the approver approve it from the email.

  Check the message headers show `dkim=pass` and `spf=pass` (with SES) in Gmail's "Show original".

**Checkpoint**: US2 is complete. Leavo is live at the company address, and only 80 and 443 are reachable.

---

## Phase 5: User Story 3 – The bill stays under $20 (Priority: P1)

**Goal**: a budget with confirmed alert recipients, only the allowed resources (FR-017), and a first bill under $20 after tax.

**Independent test**: Budgets shows `leavo-monthly` at $20 with three confirmed alerts. Resource Groups or Tag Editor for `project=leavo` lists only the FR-017 resources. The first full month's invoice, after tax, is under $20 (SC-001).

### Tests for User Story 3 (acceptance checks written first) ⚠️

- [ ] T043 [US3] Before creating anything, write the cost acceptance checklist into task-002 Notes, under "Cost checks":
  - the FR-017 allowed list
  - the three thresholds (forecast > $15, actual > $16, actual > $20) on a **whole-account budget with taxes included** (FR-016)
  - the measuring rule: tagged `project=leavo` plus SES ap-southeast-1, after tax (FR-015)
  - the response rule: within 2 working days (FR-016a).

  Confirm that every item is unchecked.

### Implementation for User Story 3

- [ ] T044 [US3] Activate the `project` cost allocation tag in Billing › Cost allocation tags (quickstart B). Tag every Leavo resource created so far with `project=leavo`.
- [ ] T045 [US3] Create the AWS Budget `leavo-monthly` (FR-016, SC-002; quickstart B.3):
  - $20 a month **filtered on `project=leavo`**, with **Taxes included** under the advanced options. **Changed 2026-12-28**: the account is the company's main account, not Leavo's alone (spec Assumptions)
  - alerts: forecast > $13.75, actual > $14.65 and actual > $18.35, sent to the operator and the budget holder
  - both recipients confirm.

  The AWS admin creates it; the operator sends them the amount, thresholds and recipients.
- [ ] T046 [US3] Use Tag Editor (all regions, including us-east-1) to list every resource tagged `project=leavo` or created for Leavo. Confirm the list matches FR-017 exactly: one instance, its static IP, automatic snapshots, the bucket, SES, one health check, ≤ 2 alarms plus the Lightsail alarms, ≤ 2 SNS topics, and one custom metric. Tick the T043 items that can be checked now.
- [ ] T047 [US3] After the first full month (quickstart G.4):
  - record the invoice figure (after tax) and the Cost Explorer figure (tag plus SES) in task-002 and in the cost doc
  - check that it's under $20 (SC-001)
  - if the forecast is above $18 for two months in a row, raise the 1 GB plan with the budget holder.

**Checkpoint**: US3 is complete. Cost guardrails are in place and confirmed.

---

## Phase 6: User Story 4 – Data is backed up and can be restored (Priority: P1)

**Goal**: daily snapshots at 02:00 SGT (7 kept), and nightly off-server copies at 01:30 SGT to S3, named with the Leavo version. Failures and missing copies alert the operator. Restores are proven by both routes.

**Independent test**: from last night's copies, rebuild Leavo on `leavo-restore-YYYYMMDD` in under 1 hour. Counts of employees, requests and ledger entries match, 3 sampled balances match, one attachment opens, and an admin signs in. Delete the instance within 8 hours.

### Tests for User Story 4 (write first, confirm they FAIL) ⚠️

- [X] T048 [P] [US4] Write `scripts/tests/test_backup_sh.py` (contracts/server-env.md; FR-019, FR-019a, FR-020, FR-021, FR-021a). Put stub `docker`, `aws` and `date` executables on `PATH` that log their arguments to a file and exit as each scenario needs. Write a temporary `backup.env`. Test cases:
  - **happy path**:
    - calls happen in this order: `docker compose exec -T leavo leavo --version`, `pg_dump -Fc`, uploads tar, `aws s3 cp` ×2, `aws cloudwatch put-metric-data --namespace Leavo/Backup --metric-name BackupSucceeded --value 1`
    - object keys are `leavo/YYYY/MM/DD/leavo-db-YYYY-MM-DD-v0.1.0.dump` and `…-uploads-…-v0.1.0.tgz`, with the UTC date (freeze it with a stub `date` on `PATH` that returns a fixed time)
    - exit 0
  - **label**: `--label pre-upgrade` gives `leavo-db-YYYY-MM-DD-pre-upgrade-v0.1.0.dump`
  - **dry run**: `--dry-run` prints the plan and calls no `aws` command
  - **version unreadable** → exit 3, a failure email (`aws ses send-email` from `ALERT_FROM` to `ALERT_TO`), no metric
  - **dump fails** → exit 3; **tar fails** → exit 4; **upload fails** → exit 5, failure email, no metric
  - **metric publish fails** after a good upload → exit 0, with a warning logged
  - **missing config key** → exit 2
  - temporary files are gone in every case
  - no secret value from `backup.env` appears in stdout or stderr
  - a second concurrent run exits without doing work (`flock`).
- [X] T049 [P] [US4] Write `scripts/tests/test_backup_units.py`:
  - `deploy/lightsail/leavo-backup.timer` has `OnCalendar=*-*-* 17:30:00 UTC` and `Persistent=true`
  - `leavo-backup.service` is `Type=oneshot`, with `WorkingDirectory=/opt/leavo` and `ExecStart=/opt/leavo/backup.sh`
  - `deploy/lightsail/iam-backup-policy.json` allows only `s3:PutObject` on `arn:aws:s3:::${BUCKET}/leavo/*`, `ses:SendEmail` with a `ses:FromAddress` condition, and `cloudwatch:PutMetricData` with `cloudwatch:namespace = Leavo/Backup`
  - the policy has no `s3:Get*`, `s3:List*` or `s3:Delete*`.
- [X] T050 [P] [US4] Write `scripts/tests/test_renovate.py` (constitution "Additional constraints"; research R13):
  - `deploy/lightsail/backup.sh` sets `AWS_CLI_IMAGE="${AWS_CLI_IMAGE:-amazon/aws-cli:X.Y.Z}"` with an exact version (not `latest` and not a major-only tag), on the line right after `# renovate: datasource=docker depName=amazon/aws-cli`
  - `renovate.json` has a `customManagers` entry with `customType: regex`, `managerFilePatterns` (or `fileMatch`) covering `deploy/lightsail/*.sh`, and a `matchStrings` regex that matches that annotated line in `backup.sh`; the test runs the regex against the file and checks it extracts `depName` and `currentValue`
  - `deploy/lightsail/docker-compose.override.yml` matches Renovate's default `docker-compose` file pattern `(^|/)(?:docker-)?compose[^/]*\.ya?ml$`, so the Caddy pin is tracked.
- [X] T051 [US4] Run pytest and confirm T048, T049 and T050 **fail** because the files don't exist.

### Implementation for User Story 4

- [X] T052 [US4] Write `deploy/lightsail/backup.sh` (bash, `set -euo pipefail`, shellcheck-clean) to the contract:
  - options `--label` and `--dry-run`
  - reads `backup.env`, validates the required keys (exit 2), and holds `flock /run/leavo-backup.lock`
  - reads the version (exit 3)
  - `pg_dump -Fc` through `docker compose exec -T db` (exit 3)
  - tars the uploads volume through a throwaway container (exit 4)
  - uploads with `docker run --rm $AWS_CLI_IMAGE s3 cp` using `--sse AES256` (exit 5)
  - publishes the metric (warn only)
  - sends a failure email through `aws ses send-email`
  - removes the temporary directory on `trap EXIT`.

  T048 now passes.
- [X] T053 [P] [US4] Write `deploy/lightsail/leavo-backup.service`, `deploy/lightsail/leavo-backup.timer` and `deploy/lightsail/iam-backup-policy.json` (with a `${BUCKET}` placeholder and a `${FROM}` placeholder for the sender) as T049 describes. Add `deploy/lightsail/backup.env.example` listing the keys from contracts/server-env.md, with no values; `AWS_CLI_IMAGE` is commented out as an optional override. T049 now passes.
- [X] T054 [US4] Add the annotated `AWS_CLI_IMAGE` default to `deploy/lightsail/backup.sh` (current `amazon/aws-cli` release, exact version). Add the `customManagers` regex rule to `renovate.json`, and check it with `npx --yes --package renovate -- renovate-config-validator`. T050 now passes.
- [X] T055 [P] [US4] Update `docs/book/src/operate/backup-restore.md` with:
  - the S3 route and the snapshot route
  - "restore onto the version in the file name, then upgrade"
  - the "working again" checks: counts, 3 balances, one attachment, admin sign-in
  - the ≤ 8-hour drill rule
  - "never export or share snapshots".

  Link it from `docs/book/src/install/lightsail.md`.
- [X] T056 [US4] Merge T048–T055 upstream with CI green, then release and push the tag to the fork (as in T035).

  **Outcome (2026-12-21):** the backup code merged in PR #2 with the kit, so it ships in the same releases and tags as T035.
- [ ] T057 [US4] **Snapshots** (FR-018, FR-018a): turn on automatic snapshots for `leavo-prod` at **18:00 UTC** (02:00 SGT); Lightsail keeps 7. Confirm that only the operator's IAM user from T004 has Lightsail access. Write "never export, copy or share snapshots" in the runbook.

  **Outcome (2026-12-24), still open:** automatic snapshots are on for `leavo-prod` at 18:00 UTC. Still to do: confirm IAM access (T004) and the runbook line (T090).
- [X] T058 [US4] **S3** (quickstart F.1; FR-019): create `aktivolabs-leavo-backups` in ap-southeast-1 with Block Public Access on, owner-enforced ownership, SSE-S3 default encryption and versioning off. Add a lifecycle rule to expire `leavo/` after **35 days** (needs the PDPA confirmation from T007). Tag `project=leavo`.

  **Outcome (2026-12-28):** the AWS admin created the bucket with Block Public Access, owner-enforced ownership, SSE-S3 and the `project=leavo` tag, but with versioning **on**, which can't be turned off again. Its lifecycle rules expire `leavo/` after 35 days, delete noncurrent versions after 1 day and remove expired delete markers. Requested from the admin: noncurrent versions kept 7 days (FR-020), and a bucket policy denying deletes to everyone. The 35 days still need T007's PDPA confirmation.
- [ ] T059 [US4] **Server key** (quickstart F.2; FR-020): **changed 2026-12-28**, back to a write-only user. The AWS admin creates `leavo-backup` with no console access, only `s3:PutObject` under `leavo/`, `ses:SendEmail` and `ses:SendRawEmail` from the Leavo sender, and `cloudwatch:PutMetricData` in `Leavo/Backup`. Put its key in `/opt/leavo/backup.env` (mode 600, root), derive Leavo's SMTP password from it (quickstart B.6), and save it in the vault. Mark its rotation date as 12 months ahead (FR-011a).

  **Outcome (2026-12-28), still open:** the key is in `/opt/leavo/backup.env` and the SMTP password derived from it is in `.env`; the old files were kept as `.bak-*` copies, to delete once the operator's second key is deactivated. With this key, listing, reading and deleting in the bucket are refused, and an SMTP login succeeds. Still to do: save the key in the vault (T005) and record its rotation date.
- [X] T060 [US4] On the server, run `./backup.sh --dry-run`, then `./backup.sh`. Both objects appear under `leavo/YYYY/MM/DD/` with the `-vX.Y.Z` suffix. Run the AccessDenied check from quickstart F.4 with the server key, and confirm the dump's object is SSE-S3 encrypted (quickstart F.3).

  **Outcome (2026-12-28):** the dry run and the real run both succeeded; `leavo-db-2026-12-28-v0.1.3.dump` and `leavo-uploads-2026-12-28-v0.1.3.tgz` are under `leavo/2026/12/28/`, both SSE-S3, and the metric was published. The server key's list, read and delete attempts were all refused. With the operator's read-only access both objects downloaded: the dump starts with `PGDMP` and the archive is a valid tarball.
- [X] T061 [US4] Install the units: `cp leavo-backup.service leavo-backup.timer /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now leavo-backup.timer`. Check that `systemctl list-timers` shows the next run at 17:30 UTC.

  **Outcome (2026-12-28):** the timer is enabled and active, and `systemd-analyze verify` passes for the service. `list-timers` shows the first run at 17:31:37 UTC, inside the timer's 2-minute random delay.
- [ ] T062 [US4] **Failure test** (FR-021): set a wrong `BACKUP_BUCKET` temporarily and run `./backup.sh`. It exits 5 and the failure email reaches the operator the same day. Restore the correct value.
- [ ] T063 [US4] **Missing-copy alarm** (FR-021a; quickstart F.3a), in ap-southeast-1:
  - create the SNS topic `leavo-alerts-sg` with the operator and the budget holder subscribed, and both confirmed
  - create the alarm `leavo-backup-missing` on `Leavo/Backup › BackupSucceeded`: Sum, 1-hour period, 26 of 26 datapoints `< 1`, **treat missing data as breaching**, notifying `leavo-alerts-sg`
  - tag both `project=leavo`.

  After the next successful run the alarm is OK.

  **Outcome (2026-12-28), still open:** `leavo-alerts-sg` and `leavo-backup-missing` exist as specified, both tagged `project=leavo`; the team mailbox is subscribed, pending confirmation. The alarm was created after the first backup's datapoint and hadn't been evaluated yet. Still to do: confirm the subscription, subscribe and confirm the budget holder, and see the alarm go to OK.

  **Update (2026-12-29):** the first nightly run by the timer succeeded, and the alarm is OK. Still to do: confirm the subscriptions.

  **Update (2026-12-29), later:** the operator confirmed the team mailbox's subscription to `leavo-alerts-sg`, so a missed backup now emails it. Still to do: subscribe and confirm the budget holder.
- [ ] T064 [US4] **Missing-copy test**: in a quiet week, disable the timer. About 26 hours after the last success, the `leavo-backup-missing` email arrives. Re-enable the timer and confirm the alarm returns to OK after the next run.
- [ ] T065 [US4] **Restore drill, S3 route** (SC-006, FR-022; quickstart F.7). Time it.
  1. Create `leavo-restore-YYYYMMDD` (2 GB, tagged `project=leavo`).
  2. Install Docker and the kit, and set `LEAVO_IMAGE` to the version in the dump's file name.
  3. An admin downloads last night's dump and archive.
  4. Follow `operate/backup-restore.md`.
  5. Check "working again": counts of employees, leave requests and ledger entries match production as of the dump; 3 sampled balances match; one attachment opens; an admin signs in through the recovery login or Mailpit.
  6. **Delete the instance within 8 hours.**

  Record the duration (< 1 hour) in the runbook.

  **Outcome (2026-12-29), passed except the attachment check; still open:**
  - **Source:** the 2026-12-28 nightly dump and archive (v0.1.3), taken after HR's setup. Production had been reset the same day, so the counts were compared with the dump itself, counted on the operator's laptop with `pg_restore -f - --data-only`.
  - **Duration:** about 10 minutes from download to the admin signing in, including the fix below.
  - **Gap found and fixed:** on a new server `pg_restore` stopped with `role "leavo_app" does not exist`, because a dump holds no roles. `operate/backup-restore.md` now creates the role before restoring.
  - **Results:**
    - `verify.sh --insecure`: 7 of 7 pass.
    - Counts match the dump: users, leave requests, ledger entries, organisations, leave types, holidays, audit log.
    - All 4 balances match.
    - The recovery login signs an admin in and lands on `/admin`.
    - Settings on the drill: jobs off and email pointed nowhere, so the restored copy sent nothing.
  - **Not covered:** an attachment, because no files had been uploaded yet. Repeat this check in the next drill once HR has uploaded one.
  - **Instance:** the operator's IAM user is denied `lightsail:DeleteInstance`. The drill instance was wiped, stopped and its ports closed; the account admin deletes it.
- [ ] T066 [US4] **Restore drill, snapshot route** (SC-006; quickstart F.8): create an instance from the latest automatic snapshot, run `./verify.sh --insecure --ip <its IP>`, check the same counts, and delete it within 8 hours. Record the result.

**Checkpoint**: US4 is complete. Both recovery routes are proven, and failures and gaps alert the operator.

---

## Phase 7: User Story 5 – The operator hears about problems (Priority: P2)

**Goal**: email alerts for high CPU, a failed status check and a failed readiness check.

**Independent test**: simulate each condition after 20:00 SGT. An alarm email arrives within the stated time, and an OK email follows.

### Tests for User Story 5 (acceptance checks written first) ⚠️

- [ ] T067 [US5] Write the three simulations and their expected emails into the runbook (T090) **before** creating the alarms:
  - **CPU**: `stress-ng --cpu 2 --timeout 15m` gives an alarm in about 10–15 minutes
  - **readiness**: `docker compose stop leavo` gives an alarm in about 3 minutes
  - **status check**: confirm the alarm's configuration only, since it can't be triggered safely.

### Implementation for User Story 5

- [ ] T068 [P] [US5] **Lightsail alarms** (FR-023): on `leavo-prod`, add CPUUtilization > 80% for 10 minutes and StatusCheckFailed ≥ 1, with email notification to the operator, and confirm the contact.

  **Outcome (2026-12-29), still open:** `leavo-prod-cpu-high` (CPUUtilization > 80, 2 of 2 five-minute periods) and `leavo-prod-status-check` (StatusCheckFailed ≥ 1, one five-minute period) exist, emailing on ALARM and OK; missing data isn't breaching. Lightsail alarms can't be tagged. The team mailbox is the Lightsail email contact in ap-southeast-1, pending verification. Still to do: verify the contact, then the simulations (T070).

  **Update (2026-12-29):** the operator verified the Lightsail email contact. Still to do: the simulations (T070).
- [ ] T069 [P] [US5] **Readiness** (FR-024; quickstart E):
  - SNS topic `leavo-alerts` in us-east-1, with the operator and the budget holder confirmed
  - Route 53 health check `leavo-prod-readyz`: endpoint by IP (static IP), HTTP, port 80, path `/readyz`, host name `leavo.aktivolabs.com`, every 30 s, threshold 3, no optional features, tagged `project=leavo`
  - a CloudWatch alarm on its `HealthCheckStatus` notifying `leavo-alerts`.

  Check in Billing after a day that the health check is billed at most $0.75.

  **Outcome (2026-12-29), still open:**
  - `leavo-alerts` exists in us-east-1, tagged `project=leavo`, with the team mailbox subscribed, pending confirmation.
  - `leavo-prod-readyz` checks `http://<static IP>/readyz` every 30 s with threshold 3, tagged `project=leavo`. All 15 checkers saw 200.
  - `leavo-prod-readyz-down` alarms on `HealthCheckStatus` below 1 for one minute (missing data breaching), on ALARM and OK. It's OK.
  - **Changed:** the health check sends no host name. With the host name, the kit's Caddyfile answered `http://HOST/readyz` with a redirect to HTTPS, against contracts/network-surface.md. The kit is fixed, `verify.sh` now checks it (`host-readyz`), and the fix is live on the server (T040). Requests by IP were never affected, so the health check can stay as it is.
  - Still to do: confirm the subscription, add the budget holder, check the bill after a day, and the simulations (T070).

  **Update (2026-12-29):** the operator confirmed the team mailbox's subscription to `leavo-alerts`. Still to do: add and confirm the budget holder, check the bill after a day, and the simulations (T070).
- [ ] T070 [US5] Run the simulations from T067 after 20:00 SGT, with notice per FR-030. Every alarm and OK email arrives. Record the times in the runbook.

**Checkpoint**: US5 is complete.

---

## Phase 8: User Story 6 – Upgrading to a new release (Priority: P2)

**Goal**: a documented, rehearsed path from an upstream release to production, with a pre-upgrade copy, checks for signature, tag commit and vulnerabilities, and a rollback that is allowed only before the finish is announced.

**Independent test**: publish a test release upstream, sync the fork, push the tag, upgrade the server, confirm it's ready, then roll back to the previous version, all within one maintenance window.

### Tests for User Story 6 (write first, confirm they FAIL) ⚠️

- [X] T071 [P] [US6] Extend `scripts/tests/test_deploy_kit.py`: `docs/book/src/operate/upgrade.md` contains the strings `backup.sh --label pre-upgrade`, `cosign verify`, `git ls-remote`, `fix forward`, `outside working hours` and `verify.sh`, and mentions the 15-minute limit. (The doc stays generic; the company's actual window, such as 20:00 SGT, goes in the runbook.) This keeps the procedure from losing its safety steps.
- [X] T072 [P] [US6] In `crates/api/src/routes/admin_instance.rs` (where `newer()` lives), check that the existing tests cover the version comparison: an update is reported when the latest upstream tag is newer than the running version, and not when they're equal or the running version is newer. If any case is missing, add it as a unit test (FR-007; US6 scenario 4). Leavo doesn't know about fork builds, so seeing an upstream version before the company has built it is expected behaviour and is documented in T073, not tested.

### Implementation for User Story 6

- [X] T073 [US6] Update `docs/book/src/operate/upgrade.md`, keeping it generic (FR-004, FR-004a, FR-030, FR-030a):
  - the maintenance window and notice (≥ 1 working day, ≤ 15 minutes)
  - the urgent-fix exception
  - sync the fork (fast-forward only), push the tag, compare tag commits with `git ls-remote`
  - `cosign verify` with the fork's workflow identity
  - the Trivy policy (CRITICAL blocks unless accepted in writing; HIGH goes in an issue labelled `security-exception` where relevant)
  - `backup.sh --label pre-upgrade`, `docker compose pull && up -d`, `verify.sh`
  - rollback only before the finish is announced; after that, fix forward or restore with HR's agreement and a re-entry notice.

  T071 now passes. Merge it upstream.
- [ ] T074 [US6] **Rehearsal** (US6 independent test): when the next upstream release exists (or a `v0.1.x` cut for this purpose), follow quickstart H end to end on `leavo-prod` inside a maintenance window. Announce it a working day ahead, upgrade, run `verify.sh`, then roll back to the previous version and run `verify.sh` again. Record the operator time (< 1 hour, SC-008) and the downtime (≤ 15 minutes).
- [ ] T075 [US6] After the rehearsal sync, confirm SC-008: `git merge-base --is-ancestor company/main origin/main` succeeds, and after the sync `git rev-parse company/main` equals `origin/main`.

**Checkpoint**: US6 is complete.

---

## Phase 9: User Story 7 – Pilot, then everyone moves over (Priority: P2)

**Goal**: one team on Leavo for three weeks with HR-checked balances, then the whole company, with Keka read-only.

**Independent test**: import the pilot team's balances, and HR compares them with Keka before employees can see them.

### Tests for User Story 7 (acceptance checks written first) ⚠️

- [ ] T076 [US7] With HR, write the pilot acceptance sheet in task-002 Notes **before importing**: the list of pilot employees, their Keka balances by leave type, the expected Leavo balances, the sign-off owner, and the go or no-go criteria for full rollout:
  - no open P1 issues
  - imported balances match Keka for 100% of pilot employees after HR review (SC-009)
  - zero unresolved balance disputes at the end of the three weeks (SC-009)
  - the SC-004 and SC-005 measurements pass. Confirm all rows are unchecked.
- [ ] T077 [P] [US7] Run `python3 -m pytest -q scripts/tests/test_keka_import.py` to confirm the importer's tests pass on the release in use, before using it on real data.

### Implementation for User Story 7

- [ ] T078 [US7] Export the pilot team's balances and history from Keka. On a laptop, not on the server, run `python3 scripts/keka_import.py --balances keka-balances.csv --history keka-history.csv --map keka-map.json --leave-year <current year> --domain aktivolabs.com --out-dir import/` (quickstart G.1). Keep the export files out of any repository and delete them after the import.
- [ ] T079 [US7] HR loads `import/` through Admin › Import, reviews the preview against T076, and approves before balances are shown (FR-028). Record HR's sign-off.
- [ ] T080 [US7] Run the three-week pilot (FR-029). Track issues and fixes in task-002 Notes, and make any fixes through upstream releases plus the US6 procedure.
- [ ] T081 [US7] **SC-004 during the pilot** (quickstart G.2): each pilot user records the arrival time and folder (inbox or spam) of their first 5 sign-in codes in a shared sheet. At the end, check ≥ 95% arrived within 30 s and none landed in spam. Also check the SES account dashboard shows a bounce rate under 2% and zero complaints (or, on the Workspace relay, no delivery failures in the admin console). Record the results in task-002 Notes.
- [ ] T082 [US7] **SC-005 during the pilot** (quickstart G.2): on 5 working days, take Leavo's `leavo_http_request_duration_seconds` histogram at 09:00 and at 18:00 SGT through the Caddy container's `wget`, using the command in quickstart G.2. For each day, `Δbucket{le="1.0"} ÷ Δcount` must be ≥ 0.95. If the 18:00 count is lower than the 09:00 count (Leavo restarted, so the counters reset), discard that day and sample another. Also time three dashboard pages (Home, Team calendar, My leave) on a phone and on a laptop with browser dev tools: each loads in under 1.5 s. Record the figures in task-002 Notes.
- [ ] T083 [US7] Hold the go or no-go review against T076, including the SC-004, SC-005 and SC-009 rows. If it's a go: import everyone else as in T078–T079, announce the switch through the all-staff channel, and set Keka to read-only until its contract ends. Within one week of the switch, confirm **SC-003**: Admin › Employees shows every active employee (about 25) has signed in at least once, and HR confirms no leave was requested in Keka after the switch date.

**Checkpoint**: all user stories are complete.

---

## Phase 10: Polish and cross-cutting concerns

- [X] T084 [P] Add the secret-rotation procedure (FR-011a) to `docs/book/src/operate/`: the SES SMTP and backup keys every 12 months and when someone leaves; the signing key and DB password on suspected compromise, noting that a signing-key rotation signs everyone out.
- [X] T085 [P] Add the emergency-key procedure (FR-010b) to `docs/book/src/install/lightsail.md`: open 22 to one `/32`, connect, remove the rule, log the date, person and reason.
- [X] T086 [P] Add "making the fork the main repository" (research R19) to `docs/book/src/operate/upgrade.md`, or a new `docs/book/src/operate/fork.md` linked from `SUMMARY.md`: change `UPSTREAM` in the workflows and in `scripts/tests/test_workflows.py`, change `LATEST_RELEASE_URL`, and turn on schedules if wanted.
- [X] T087 [P] Record the maintenance notice template (≥ 1 working day ahead, ≤ 15 minutes, the all-staff channel) in the runbook. The generic template is in `docs/book/src/operate/upgrade.md`; the operator copies it into the runbook with the company's channel and window.
- [X] T088 Run the full local suite: pytest, `cargo test --workspace`, `actionlint`, `shellcheck`, `scripts/ci/lightsail_kit_smoke.sh` and `mdbook build docs/book`. All green.
- [ ] T089 Walk through [quickstart.md](quickstart.md) A–H against production, and tick every step in task-002.
- [ ] T090 Write the **one-page runbook** (FR-025) in the company's internal wiki or the vault's notes, **not** in either repository. It covers:
  - the named operator and backup admin
  - every AWS resource, its region and console link
  - DNS records and their owner
  - where the secrets are
  - the alert topics and recipients
  - the backup, restore, upgrade, rollback, rotation, emergency-key and fork-promotion procedures (links to the docs)
  - the drill log, access log and contacts.
- [ ] T091 Schedule the recurring duties in the operator's calendar:
  - a quarterly restore drill (FR-022)
  - yearly key rotation (FR-011a)
  - a monthly bill check against the budget
  - an access review when anyone leaves.
- [ ] T092 **SC-010 at the end of the first quarter** (quickstart G.5): in CloudWatch us-east-1, read `AWS/Route53 › HealthCheckPercentageHealthy` for `leavo-prod-readyz`, 1-hour period. For each working day, average 01:00–10:00 UTC (09:00–18:00 SGT), leaving out announced maintenance. A day is available at ≥ 99%. Check ≥ 99% of working days are available and record the result in task-002 and the runbook.
- [ ] T093 Update `future-tasks/task-002-deploy-aws-lightsail.md` (status → Done, with the first-bill figure) and `future-tasks/README.md` (status column). Update the cost doc with the real monthly figure.

---

## Dependencies and execution order

### Phase dependencies

- **Setup (Phase 1)**: no dependencies.
- **Foundational (Phase 2)**: no repository dependency, so start on day 1 in parallel with Phase 1 and US1. It blocks every AWS task in US2–US5.
- **US1 (Phase 3)**: depends on Setup. T020 needs the copyright sign-off (T007). T024's pull token needs the vault (T005).
- **US2 (Phase 4)**: kit tests and code (T026–T035) depend only on Setup and can run in parallel with US1. Server tasks (T036–T042) need US1 (a company build), Foundational (IAM, SES) and T035 (the kit in a release).
- **US3 (Phase 5)**: T043–T046 can start once Foundational is done. T047 waits for the first full month after US2.
- **US4 (Phase 6)**: repository tasks (T048–T056) can run in parallel with US1 and US2. Server tasks need US2 to be live. **The restore drill (T065) must pass before US7.**
- **US5 (Phase 7)**: needs US2 to be live.
- **US6 (Phase 8)**: docs (T071–T073) at any time after Setup. The rehearsal (T074–T075) needs US2 and US4 (`backup.sh`), plus a second release.
- **US7 (Phase 9)**: needs US2, US3 (budget live), US4 (drill passed) and US5.
- **Polish (Phase 10)**: T084–T087 at any time. T088–T091 and T093 last. T092 (SC-010) at the end of the first quarter after go-live.

### User story dependencies

```text
Setup ─┬─► US1 (release) ─┬─► US2 server ─┬─► US4 server + drill ─┐
       │                  │               ├─► US5 alarms ────────┼─► US7 pilot ─► Polish
       ├─► US2 kit code ──┘               └─► US6 rehearsal      │
       ├─► US4 backup code                                       │
       └─► US6 docs         Foundational ─► US3 budget ──────────┘
```

### Within each user story

- Write the tests or acceptance checks, run them, and **see them fail**, before any implementation task.
- Repository changes come before release, release before fork tag, and fork tag before server.
- Commit after each green task group. Upstream PRs only, with DCO sign-off.

### Parallel opportunities

- T002 and T003. T004–T007.
- All US1 tests (T008–T012) together, then T014, T015, T017, T018 and T019 together (T016 is the only `release.yml` edit).
- US2 tests T026–T028 together, then T030–T032 and T034 together.
- US4 tests T048, T049 and T050 together, then T053 and T055 alongside T052. T054 follows T052 (same file, `backup.sh`).
- US5 alarms T068 and T069.
- Polish docs T084–T087.
- **Cross-story**: the maintainer can build the US2 kit and US4 backup code while US1's PR is in review. The operator works through Foundational and US3 at the same time.

---

## Parallel example: User Story 1

```bash
# Tests first, all in parallel (different files):
Task: "T008 scripts/tests/test_licence.py"
Task: "T009 scripts/tests/test_release_config.py"
Task: "T010 scripts/tests/test_workflows.py"
Task: "T011 scripts/tests/test_no_placeholders.py"
Task: "T012 unit test in crates/api/src/releases.rs"
# T013: run and see them fail. Then, in parallel:
Task: "T014 LICENSE + Cargo.toml + crates + web/package.json + README"
Task: "T015 release-please-config.json + version marker"
Task: "T017 guards in demo-reset.yml and docs.yml"
Task: "T018 LATEST_RELEASE_URL"
Task: "T019 leavo-hq placeholders"
# T016 release.yml on its own, then T020 PR.
```

## Parallel example: User Story 4

```bash
Task: "T048 scripts/tests/test_backup_sh.py"
Task: "T049 scripts/tests/test_backup_units.py"
Task: "T050 scripts/tests/test_renovate.py"
# T051: see them fail. Then:
Task: "T052 deploy/lightsail/backup.sh"
Task: "T053 units, IAM policy, backup.env.example"
Task: "T055 docs/book/src/operate/backup-restore.md"
```

---

## Implementation strategy

### MVP first (User Story 1)

1. Phase 1 Setup, and start Phase 2 Foundational the same day.
2. US1: tests, one upstream PR, `v0.1.0`, fork, company build.
3. **Stop and validate**: a signed, scanned company build exists, and the pipeline tests guard it. This fixes today's broken release on its own, even with no server.

### Incremental delivery

1. US1 gives a release.
2. US2 gives Leavo live at the company address, for internal testing only, without announcing it.
3. US3 gives cost guardrails (in parallel with US2).
4. US4 gives backups and a proven restore. **This is the go-live gate.**
5. US5 gives alerts.
6. US7 gives the pilot and then everyone.
7. US6 is rehearsed with the first real upstream release after go-live.

### Two-person strategy

- **Maintainer**: US1 → US2 kit → US4 backup code → US6 docs → Polish docs.
- **Operator**: Foundational → US3 → US2 server (after the company build) → US4 server and drills → US5 → US7 with HR.

---

## Notes

- [P] means different files and no dependency on an unfinished task.
- No new Leavo environment variables, and no application behaviour changes except the update-check URL (constitution II and VIII).
- The kit in `deploy/lightsail/` stays generic. Company values exist only in `/opt/leavo/.env`, `/opt/leavo/backup.env`, AWS, DNS and the runbook.
- Never commit Keka exports, `.env`, `backup.env` or keys. Never use the root AWS user.
- Infrastructure changes that interrupt Leavo follow FR-030: after 20:00 SGT or at weekends, with notice.
