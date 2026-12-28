# Quickstart: Deploy Leavo to Aktivolabs' Lightsail

**Feature**: [spec.md](spec.md) · **Plan**: [plan.md](plan.md)

This is the operator's walkthrough, start to finish, and the manual checks behind each user story. The detail is in [research.md](research.md) and [contracts/](contracts/). Work through the parts in order. Part B can start on day 1, because AWS can take up to a day to approve email sending.

Values used: host `leavo.aktivolabs.com`, region `ap-southeast-1`, fork `aktivolabs/Leavo`, image `ghcr.io/aktivolabs/leavo:0`.

---

## A. Release and fork (User Story 1)

1. **Upstream**: merge the PR with the licence, release, workflow and update-check changes, with CI green.
2. **Upstream**: merge the release PR that release-please opens. Check that:
   - the GitHub release `v0.1.0` exists, with `docker-compose.yml` and `.env.example`
   - `ghcr.io/saurabhkashyap259/leavo:0.1.0` exists.
3. **Company org owner**: create the company copy. It's private, so it's an ordinary repository, not a GitHub fork (a fork of a public repository can't be private):
   ```bash
   gh repo create Aktivolabs/Leavo --private
   git remote add company https://github.com/Aktivolabs/Leavo.git
   git push company origin/main:main
   ```
   Then, in the copy:
   - Settings › Actions › Workflow permissions › Read and write
   - Rules › branch ruleset on `main`: no force-push, no deletion (changes only by a fast-forward push of upstream's `main`)
   - Rules › tag ruleset on `v*`: creation only by admins (the operator and the backup admin); no updates or deletions (FR-006a)
   - leave scheduled workflows off.
4. Push the tag to the fork:
   ```bash
   git fetch origin --tags && git push company v0.1.3
   git ls-remote origin 'refs/tags/v0.1.3*'; git ls-remote company 'refs/tags/v0.1.3*'   # same commit(s)
   ```
5. Wait for the fork's `release` run. Then:
   - check that `ghcr.io/aktivolabs/leavo:0.1.3`, `:0.1` and `:0` exist
   - keep the package **private**, check it's linked to the copy, and create the server's read-only pull token (`read:packages` only) in the vault
   - check the build: `cosign verify ghcr.io/aktivolabs/leavo:0.1.3 --certificate-identity-regexp '^https://github.com/Aktivolabs/Leavo/\.github/workflows/release\.yml@refs/tags/v' --certificate-oidc-issuer https://token.actions.githubusercontent.com`
   - check the Trivy step: no unfixed CRITICAL findings (FR-004).
6. Confirm the upstream-only workflows didn't run in the fork: the Actions tab shows no `release-please`, `demo-reset` or `docs` runs.
7. **First-release gate (FR-002a)**: also check that `:0.1.0`, `:0.1` and `:0` list both `linux/amd64` and `linux/arm64` in both registries (`docker buildx imagetools inspect`), and that the upstream `upgrade-test` log says `no previous release yet; skipping`.

## B. AWS account, budget and email (User Stories 2 and 3)

1. Sign in with the operator's IAM user and MFA, not root. Region: **Asia Pacific (Singapore)**.
2. **Billing › Cost allocation tags**: activate `project`.
3. **Budgets**: create `leavo-monthly`, a cost budget of $20 a month **filtered on the tag `project=leavo`**, with **Taxes included** under the advanced options (FR-016). Alerts:
   - forecast > $13.75
   - actual > $14.65
   - actual > $18.35.

   Recipients: the operator and the budget holder. The thresholds leave room for tax and SES usage, which carry no tags. On an account that runs only Leavo you can instead budget the whole account, with alerts at $15, $16 and $20, and turn on Cost Anomaly Detection.
4. **SES › Identities › Create identity**, domain `aktivolabs.com`:
   - Easy DKIM, RSA 2048
   - custom MAIL FROM domain `ses-bounce.aktivolabs.com`.

   Give the IT admin the 3 DKIM CNAMEs, plus the MX and SPF records for the MAIL FROM subdomain. **Don't change the root SPF record.**
5. **SES › Account dashboard › Request production access**: transactional email, about 25 internal recipients, sign-in codes and approval notices, bounces and complaints handled through SES.
6. **SMTP credentials**: don't use **Create SMTP credentials** (it makes a new IAM user). The SMTP user name is the server access key's ID (F.2), and the password is derived from its secret with AWS's documented SMTP-password conversion for ap-southeast-1. Save them to the password manager. Set `EMAIL_FROM=Leavo <team mailbox>`, the existing team mailbox, which receives bounces and replies.
7. If production access hasn't arrived by deploy day, use the fallback:
   - a Google Workspace admin adds an SMTP relay rule that allows the static IP (from part C) and requires TLS
   - use `SMTP_URL=smtp://smtp-relay.gmail.com:587?tls=required`.

## C. Server (User Story 2)

1. **Lightsail › Create instance**:
   - ap-southeast-1a, Linux/Unix, OS only, **Ubuntu 24.04 LTS**, **2 GB** plan
   - name `leavo-prod`, tags `project=leavo` and `env=prod`.
2. **Networking**: create the static IP `leavo-prod-ip` and attach it. Set the firewall as in [contracts/network-surface.md](contracts/network-surface.md):
   - 80 and 443 open to any
   - 22 set to **Restrict to Lightsail browser SSH**
   - nothing else; apply the same rules to IPv6.
3. **Snapshots**: turn on automatic snapshots at **18:00 UTC**.
4. **Metrics › Alarms**:
   - CPU > 80% for 2 of 2 five-minute periods
   - StatusCheckFailed ≥ 1.

   Add the operator as a notification contact and confirm the email.
5. **DNS**: the IT admin creates an A record `leavo.aktivolabs.com → <static IP>`, and an AAAA record if IPv6 is used. Wait until `dig +short leavo.aktivolabs.com` returns the IP.
6. Connect through the **browser SSH** button, then:
   ```bash
   sudo -i
   apt-get update && apt-get -y full-upgrade && apt-get -y install unattended-upgrades
   dpkg-reconfigure -f noninteractive unattended-upgrades
   fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
   echo '/swapfile none swap sw 0 0' >> /etc/fstab && sysctl -w vm.swappiness=10
   # Docker Engine + Compose plugin from Docker's apt repository (docs.docker.com/engine/install/ubuntu)
   cat > /etc/docker/daemon.json <<'JSON'
   {"log-driver":"json-file","log-opts":{"max-size":"10m","max-file":"5"}}
   JSON
   systemctl restart docker
   ```

## D. Deploy Leavo (User Story 2)

1. As root, in `/opt/leavo`:
   - get the release's `docker-compose.yml` and `.env.example` (`v0.1.0`)
   - get `docker-compose.override.yml`, `Caddyfile`, `backup.sh`, `verify.sh` and the systemd units from `deploy/lightsail/` at the same tag.
2. Create `.env` from [contracts/server-env.md](contracts/server-env.md), then `chmod 600 .env`. Save a copy in the password manager.
3. `docker compose up -d`, then `docker compose logs -f caddy` until the certificate is issued.
4. `./verify.sh`. Every line must say `PASS`.
5. From a laptop, `nmap -Pn -p- <static IP>`: only 80 and 443 are open; 22 is filtered (SC-007).
6. Setup:
   - `docker compose logs leavo | grep "Setup token"`
   - open `https://leavo.aktivolabs.com/setup`
   - organisation **Aktivolabs**, domain **aktivolabs.com**, time zone **Asia/Singapore**
   - first admin: the Head of HR
   - leave policies and holidays as confirmed by HR.
7. **End-to-end check (SC-004)**:
   - sign in from a phone and a laptop; the code arrives in under 30 s and not in spam
   - in Gmail, *Show original* shows DKIM=PASS, SPF=PASS and DMARC=PASS for aktivolabs.com
   - submit a request; the approver gets the email and approves it.

## E. Monitoring (User Story 5)

1. **SNS** (us-east-1): create the topic `leavo-alerts`. Subscribe the operator's and the budget holder's emails, and confirm both.
2. **Route 53 › Health checks**: create `leavo-prod-readyz`:
   - endpoint by IP: the static IP, HTTP, port 80, path `/readyz`, host name `leavo.aktivolabs.com`
   - every 30 s, failure threshold 3
   - tag `project=leavo`
   - add an alarm that notifies `leavo-alerts`.
   - The endpoint returns only `ready` or `not ready`, so leaving it public over HTTP is accepted (spec Assumptions).
3. **Test it**:
   - `docker compose stop leavo`; within about 3 minutes the alarm email arrives
   - `docker compose start leavo`; an OK email follows.

   Do this after 20:00 SGT (FR-030).

## F. Backups and restore drill (User Story 4)

1. **S3**, ap-southeast-1: create the bucket `aktivolabs-leavo-backups`:
   - Block Public Access on, owner-enforced ownership, SSE-S3, versioning off
   - lifecycle rule: expire objects with prefix `leavo/` after **35 days**. If versioning is on, also delete noncurrent versions after 7 days and remove expired delete markers, or expired copies are kept forever
   - bucket policy: deny `s3:DeleteObject`, `s3:DeleteObjectVersion` and `s3:DeleteBucket` to every principal. Lifecycle rules still work
   - tag `project=leavo`.
2. **Server key** (spec FR-020): create user `leavo-backup`, with no console access, and this inline policy. If Leavo's SMTP password is derived from this key (B.6), also allow `ses:SendRawEmail` under the same condition:
   ```json
   {"Version":"2012-10-17","Statement":[
     {"Effect":"Allow","Action":"s3:PutObject","Resource":"arn:aws:s3:::aktivolabs-leavo-backups/leavo/*"},
     {"Effect":"Allow","Action":"ses:SendEmail","Resource":"*",
      "Condition":{"StringEquals":{"ses:FromAddress":"<sender address>"}}},
     {"Effect":"Allow","Action":"cloudwatch:PutMetricData","Resource":"*",
      "Condition":{"StringEquals":{"cloudwatch:namespace":"Leavo/Backup"}}}]}
   ```
   Create an access key, put it in `/opt/leavo/backup.env` (mode 600), and save it in the password manager.
3. `./backup.sh --dry-run`, then `./backup.sh`. Both objects appear under `leavo/YYYY/MM/DD/`, with names ending in `-vX.Y.Z` (the running version).
3a. **Missing-copy alarm (FR-021a)**. In ap-southeast-1:
   - create the SNS topic `leavo-alerts-sg` with the same two subscribers, and confirm both
   - create the alarm `leavo-backup-missing` on `Leavo/Backup › BackupSucceeded`: Sum, period 1 hour, 26 of 26 datapoints below 1, **treat missing data as breaching**; it notifies `leavo-alerts-sg`
   - tag both `project=leavo`.

   After the first successful run the alarm goes to OK. To test it, disable the timer in a quiet week: the alert arrives about 26 hours after the last success. Then re-enable the timer.
4. Check that the backup user can't read or delete: `aws s3 ls` and `aws s3 rm` with its keys both return **AccessDenied**.
5. Install and start the timer:
   ```bash
   cp leavo-backup.* /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now leavo-backup.timer
   ```
6. Test a failure: set a wrong bucket temporarily. The run exits with 5 and the failure email arrives. Put the bucket back.
7. **Restore drill (SC-006, FR-022)**: before go-live, then every quarter. Time it; the target is under 1 hour. The drill instance lives **at most 8 hours** (about $0.13).
   1. Create the instance `leavo-restore-YYYYMMDD` (2 GB), install Docker, and copy the kit and `.env`, setting `LEAVO_IMAGE` to the version in the dump's name, using a test host or `--insecure`.
   2. An admin downloads last night's dump and archive.
   3. Follow `operate/backup-restore.md › Restore`.
   4. Check that "working again" holds: the counts of employees, leave requests and ledger entries match the source; 3 sampled balances match; one attachment opens.
   5. Sign in as an admin through Mailpit or the recovery login.
   6. **Delete the instance within 8 hours of creating it.** Record the date and time taken in the runbook.
8. **Snapshot route (SC-006, once before go-live)**: create an instance from the latest automatic snapshot, run `./verify.sh --insecure --ip <its IP>`, check the same counts, and delete it within 8 hours.
9. **Never** export, copy or share a snapshot (FR-018a).

## G. Pilot and rollout (User Story 7)

1. Export the pilot team's balances and history from Keka. Convert them on a laptop, not on the server:
   ```bash
   python3 scripts/keka_import.py --balances keka-balances.csv --history keka-history.csv \
     --map keka-map.json --leave-year 2027 --domain aktivolabs.com --out-dir import/
   ```
   Load the output through Admin › Import, where HR checks the preview. HR approves the balances before they're shown to employees. The leave year here is an example; use the current one.
2. Run the pilot for three weeks. Track issues in the task's **Notes**. During the pilot, measure:
   - **SC-004**: each pilot user notes the arrival time and folder (inbox or spam) of their first 5 sign-in codes. The target is ≥ 95% within 30 s and none in spam. Also check the SES bounce and complaint rates.
   - **SC-005**: on 5 working days, take the latency histogram at 09:00 and at 18:00 SGT as root on the server. It's read through the Caddy container, which is on the same network as Leavo, so no extra image is needed:
     ```bash
     cd /opt/leavo && set -a && . ./.env && set +a
     docker compose exec -T caddy wget -qO- --header "Authorization: Bearer $LEAVO_METRICS_TOKEN" \
       http://leavo:8080/metrics | grep leavo_http_request_duration_seconds_
     ```
     The output holds only counters, but never paste the command with the token expanded. For each day, `(bucket{le="1.0"} at 18:00 − at 09:00) ÷ (count at 18:00 − at 09:00)` must be ≥ 0.95. If the 18:00 count is lower than the 09:00 count, Leavo restarted and the counters reset; discard that day and sample another. Also time three dashboard pages on a phone and a laptop: each loads in under 1.5 s.
3. Import everyone else, announce the switch, and keep Keka read-only until its contract ends.
4. After the first full month, record Leavo's bill in task 002. It must be under $20 (SC-001).
5. **SC-010**, at the end of the first quarter: in CloudWatch (us-east-1), read `AWS/Route53 › HealthCheckPercentageHealthy` for `leavo-prod-readyz` with a 1-hour period. For each working day, average the 09:00–18:00 SGT hours (01:00–10:00 UTC). A day counts as available at ≥ 99%. At least 99% of working days must be available, leaving out announced maintenance.

## H. Every upgrade (User Story 6)

Do this after 20:00 SGT or at a weekend. Announce it at least 1 working day ahead in the all-staff channel, and keep the interruption to 15 minutes or less (FR-030). An urgent security fix or outage recovery may happen at any time, with as much notice as possible and the HR admin informed.

1. Upstream has released `vX.Y.Z`. Bring it into the company copy (the `main` push must fast-forward):
   ```bash
   git fetch origin --tags && git push company origin/main:main && git push company vX.Y.Z
   ```
   Wait until the fork's image is signed and scanned. Then, before touching the server:
   - check that the tag's commit is the same in both repositories (as in A.4)
   - `cosign verify ghcr.io/aktivolabs/leavo:X.Y.Z` with the identity from A.5 (FR-004a)
   - check the Trivy result: unfixed CRITICAL findings block the upgrade unless an acceptance is recorded (FR-004); HIGH findings go in an upstream issue.

   The instance page may already have shown `vX.Y.Z` as available before this step; that's expected (FR-007).
2. On the server:
   ```bash
   ./backup.sh --label pre-upgrade && docker compose pull && docker compose up -d && ./verify.sh
   ```
3. **Roll back** if `verify.sh` fails, **before** announcing that the upgrade is finished (FR-030a). After employees have used the new version, fix forward instead; a rollback then needs the HR admin's agreement and a notice listing what must be entered again. Steps:
   1. set `LEAVO_IMAGE=ghcr.io/aktivolabs/leavo:<previous X.Y.Z>`
   2. `docker compose down`
   3. restore the `pre-upgrade` dump
   4. `docker compose up -d && ./verify.sh`.
