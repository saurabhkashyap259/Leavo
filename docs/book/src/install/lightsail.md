# AWS Lightsail (one server, about $12–15 a month)

One Lightsail instance runs Leavo, PostgreSQL and Caddy (automatic HTTPS) with Docker Compose.
Backups go to the instance's daily snapshots and, every night, to an S3 bucket. This suits a
company of up to a few hundred people.

You'll need: an AWS account, a domain whose DNS you can change, and an email sender (Amazon SES,
or your mail provider's SMTP relay).

The files used here are in the repository's
[`deploy/lightsail/`](https://github.com/saurabhkashyap259/Leavo/tree/main/deploy/lightsail)
folder. Take them from the release tag you install.

## 1. Create the server

1. Lightsail › **Create instance**: Linux, **Ubuntu 24.04 LTS**, the region nearest your people,
   the **2 GB** plan. Add a tag such as `project=leavo` so you can find its cost later.
2. **Networking › Create static IP** and attach it to the instance.
3. **Networking › IPv4 and IPv6 firewall**: allow **HTTP (80)** and **HTTPS (443)** from
   anywhere. For **SSH (22)**, choose **Restrict to Lightsail browser SSH**. Remove anything else.
   You administer the server from the Lightsail console's browser SSH, signed in with your own
   AWS user and MFA.
4. In your DNS, add an `A` record for the Leavo address (for example `leave.example.com`) pointing
   at the static IP.

## 2. Prepare the server

In browser SSH, as root (`sudo -i`):

```bash
# Docker Engine and the Compose plugin
curl -fsSL https://get.docker.com | sh

# Cap container logs at 10 MB × 5 files each
cat > /etc/docker/daemon.json <<'EOF'
{ "log-driver": "json-file", "log-opts": { "max-size": "10m", "max-file": "5" } }
EOF
systemctl restart docker

# Security updates every day; reboot at 19:00 UTC if an update needs it (pick a quiet hour)
apt-get install -y unattended-upgrades
cat > /etc/apt/apt.conf.d/52leavo <<'EOF'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "19:00";
EOF

# 1 GB of swap, used only when memory runs short (for example during an image pull)
fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
echo 'vm.swappiness=10' > /etc/sysctl.d/99-swappiness.conf && sysctl --system
```

The server's clock stays on UTC; Leavo's office time zone is set in its setup wizard.

## 3. Install Leavo

```bash
mkdir -p /opt/leavo && cd /opt/leavo
V=vX.Y.Z   # the release you're installing
REL=https://github.com/saurabhkashyap259/Leavo/releases/download/$V
RAW=https://raw.githubusercontent.com/saurabhkashyap259/Leavo/$V/deploy/lightsail
curl -fsSLO $REL/docker-compose.yml
curl -fsSL $REL/env.example -o .env
for f in docker-compose.override.yml Caddyfile verify.sh backup.sh backup.env.example \
         leavo-backup.service leavo-backup.timer iam-backup-policy.json; do
  curl -fsSLO "$RAW/$f"
done
chmod 700 verify.sh backup.sh && chmod 600 .env
```

Edit `.env` ([all settings](../operate/configuration.md)). Besides `DB_PASSWORD`,
`LEAVO_SECRET_KEY`, `SMTP_URL` and `EMAIL_FROM`, set:

```bash
LEAVO_BASE_URL=https://leave.example.com
LEAVO_HOST=leave.example.com
ACME_EMAIL=you@example.com
LEAVO_TRUSTED_PROXIES=172.30.0.0/24
LEAVO_METRICS_TOKEN=<openssl rand -hex 24>
```

`LEAVO_TRUSTED_PROXIES` must equal the network subnet in `docker-compose.override.yml`, so that
sign-in rate limits see each person's address rather than Caddy's.

If you run [your own copy](../operate/fork.md), use its image rather than upstream's. Add this to
`.env`, with the version you're installing:

```bash
LEAVO_IMAGE=ghcr.io/<owner>/leavo:X.Y
```

If that copy is private, its image is too. Log the server in once with a read-only token (a
classic personal access token with only `read:packages`). `read -s` keeps it out of the shell
history and off the command line:

```bash
read -rs TOKEN && echo "$TOKEN" | docker login ghcr.io -u <account> --password-stdin && unset TOKEN
```

Docker stores it in `/root/.docker/config.json`; [rotate it](../operate/secret-rotation.md#registry-pull-token)
before it expires.

Start it and check it:

```bash
docker compose up -d
./verify.sh
```

`verify.sh` checks HTTPS readiness, the certificate, the HTTP redirect, readiness over plain
HTTP by IP and by host name, that `/metrics` is hidden, that only Caddy publishes ports, and the running version. Every line
should say `PASS`. From your own computer, `nmap -Pn -p- <static IP>` should show only 80 and 443
open.

Then `docker compose logs leavo | grep "Setup token"` and open `https://leave.example.com/setup`.

## 4. Email

**Amazon SES** (in the same region): verify your domain with Easy DKIM, set a custom MAIL FROM
subdomain, and add the DNS records SES gives you. Keep your existing SPF record; SES's MAIL FROM
subdomain has its own. New accounts can only send to verified addresses until you request
production access, so request it on day one. Then create SMTP credentials and set
`SMTP_URL=smtps://<user>:<password>@email-smtp.<region>.amazonaws.com:465`.

**Or your mail provider's relay**, for example Google Workspace's SMTP relay restricted to your
static IP: `SMTP_URL=smtp://smtp-relay.gmail.com:587?tls=required`.

## 5. Backups

**Snapshots.** Instance › **Snapshots › Automatic snapshots**: on, at a time after the nightly
copy below (for example 18:00 UTC). Lightsail keeps the last 7. Snapshots contain `.env` and
`backup.env`, so never export or share them.

**Nightly copy to S3.**

1. Create an S3 bucket in the same region: Block Public Access on, default encryption SSE-S3,
   versioning off, and a lifecycle rule that expires objects under `leavo/` after the number of
   days your data-protection rules allow (for example 35).
2. Create an IAM user with no console access. Attach `iam-backup-policy.json` as an inline
   policy after replacing `${BUCKET}` and `${FROM}`. It can only add backups, send the failure
   email and publish one metric. It can't list, read or delete backups.
3. `cp backup.env.example backup.env && chmod 600 backup.env`, and fill it in with the bucket,
   region, that user's access key, and the alert addresses.
4. Test it: `./backup.sh --dry-run`, then `./backup.sh`. Two objects appear under
   `leavo/YYYY/MM/DD/`, named with the date and the Leavo version.
5. Schedule it:

   ```bash
   cp leavo-backup.service leavo-backup.timer /etc/systemd/system/
   systemctl daemon-reload && systemctl enable --now leavo-backup.timer
   ```

6. Test a failure: put a wrong bucket name in `backup.env`, run `./backup.sh` (it exits 5 and
   emails `ALERT_TO`), then put it back.

**Missing-copy alarm.** `backup.sh` publishes `Leavo/Backup › BackupSucceeded` after each good
run. In CloudWatch (same region), create an alarm on it: Sum, 1-hour period, 26 out of 26
datapoints below 1, **treat missing data as breaching**, notifying an SNS topic you subscribe
to. It fires if no copy has succeeded for 26 hours, for any reason.

Restoring is described in [Back up and restore](../operate/backup-restore.md). Rehearse it on a
temporary instance before you go live, and delete that instance when you're done.

## 6. Monitoring

- **Lightsail alarms** on the instance: CPU utilisation above 80% for 10 minutes, and status
  check failed, with email notification.
- **Route 53 health check** (first 50 for AWS endpoints are free): HTTP, the static IP, port 80,
  path `/readyz`, host name `leave.example.com`, every 30 seconds, failure threshold 3. Add a
  CloudWatch alarm on it (in us-east-1) that emails you through SNS. Only `/readyz` answers over
  plain HTTP, and it says only `ready` or `not ready`.
- **AWS Budgets**: a monthly budget with email alerts, so a mistake can't run up the bill.

## 7. Emergency access with the SSH key

If the Lightsail console's browser SSH is unavailable:

1. Add a temporary firewall rule for port 22 from your own address only (`x.x.x.x/32`).
2. Connect with the instance's key pair (kept in your password manager).
3. Remove the rule when you're done.
4. Write down the date, who connected and why.

## Upgrading

Follow [Upgrade](../operate/upgrade.md). With this kit, run `./backup.sh --label pre-upgrade`
before pulling, and `./verify.sh` after.
