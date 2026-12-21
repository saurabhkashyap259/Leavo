# Rotate secrets

| Secret | Where it lives | Rotate |
|--------|----------------|--------|
| Email credentials (`SMTP_URL`, e.g. Amazon SES SMTP) | `.env` | **every 12 months**, and when someone who had access leaves |
| Backup user's access key (Lightsail kit) | `backup.env` | **every 12 months**, and when someone who had access leaves |
| `LEAVO_METRICS_TOKEN` | `.env` | when someone who had access leaves |
| `LEAVO_SECRET_KEY` (signing key) | `.env` | only after a suspected compromise: it signs everyone out |
| `DB_PASSWORD` | `.env` | only after a suspected compromise |
| Registry pull token (private image only) | `/root/.docker/config.json` | **before it expires**, and when someone who had access leaves |

Keep a copy of each new value in your password manager, and update your backup of `.env`.
Run these as root in the install directory (for example `/opt/leavo`).

## Email credentials

1. Create new credentials with your provider. With Amazon SES: **SMTP settings › Create SMTP
   credentials**, which creates a new IAM user.
2. Put them in `SMTP_URL` in `.env` (URL-encode any special characters), then
   `docker compose up -d`.
3. Sign in with an emailed code to prove mail still flows.
4. Delete the old credentials (with SES, delete the old SMTP IAM user).

## Backup user's access key

1. In IAM, create a **second** access key for the backup user (a user can have two).
2. Put it in `backup.env`, then run `./backup.sh` and check that the two new objects appear.
3. Delete the old access key.

## Registry pull token

Only needed if you run a [private copy](fork.md#a-public-fork-or-a-private-copy), whose image is
private.

1. Create a new classic personal access token with only the `read:packages` scope, from the same
   account as before.
2. On the server, log in with it (it replaces the stored one), then check a pull works:

   ```bash
   read -rs TOKEN && echo "$TOKEN" | docker login ghcr.io -u <account> --password-stdin
   docker compose pull leavo
   ```

3. Delete the old token in GitHub.

## Metrics token

```bash
NEW=$(openssl rand -hex 24)
sed -i "s/^LEAVO_METRICS_TOKEN=.*/LEAVO_METRICS_TOKEN=$NEW/" .env
docker compose up -d
```

Update anything that scrapes `/metrics`.

## Database password

PostgreSQL only reads `DB_PASSWORD` when the database is first created, so change it in the
database first, then in `.env`:

```bash
NEW=$(openssl rand -hex 24)
docker compose exec -T db psql -U leavo -d leavo -c "ALTER USER leavo PASSWORD '$NEW'"
sed -i "s/^DB_PASSWORD=.*/DB_PASSWORD=$NEW/" .env
docker compose up -d
```

## The signing key (`LEAVO_SECRET_KEY`)

`LEAVO_SECRET_KEY` signs sign-in codes, sessions and the Approve/Reject links in emails. Rotate
it after a suspected compromise of the server or the `.env` file.

```bash
NEW=$(openssl rand -hex 32)
sed -i "s/^LEAVO_SECRET_KEY=.*/LEAVO_SECRET_KEY=$NEW/" .env
docker compose up -d
```

On start Leavo notices the key changed and:

- signs **everyone** out, on every device;
- voids sign-in and recovery codes that were not used yet;
- voids Approve/Reject links in emails already sent (approvers decide in the app instead).

The log says `LEAVO_SECRET_KEY changed: everyone was signed out`. Leavo stores only a one-way
fingerprint of the key, never the key. Update your backup of `.env` afterwards.

To sign everyone out **without** changing the key (for example after an employee's laptop was
stolen), an admin can use *Sign everyone out* (`POST /api/v1/admin/org/sign-out-all`).
