# Back up and restore

Back up three things **together**:

1. **The database** — `pg_dump -Fc`, or your managed database's snapshots.
2. **Uploaded files** — the `uploads` volume or your S3 bucket.
3. **`.env`** — it holds `LEAVO_SECRET_KEY`.

With the bundled Compose file:

```bash
docker compose exec -T db pg_dump -U leavo -Fc leavo > leavo-$(date +%F).dump
docker run --rm -v leavo_uploads:/data -v "$PWD":/backup alpine \
  tar czf /backup/uploads-$(date +%F).tgz -C /data .
cp .env env-$(date +%F).backup
```

Keep copies off the server and test a restore now and then. On AWS Lightsail, the
[deploy kit](../install/lightsail.md#5-backups) does this every night with `backup.sh`: the dump
and the uploads archive go to S3 as `leavo-db-YYYY-MM-DD-vX.Y.Z.dump` and
`leavo-uploads-YYYY-MM-DD-vX.Y.Z.tgz`, where `vX.Y.Z` is the Leavo version that was running.

## Restore

Restore into the **same Leavo version** the backup came from (the `vX.Y.Z` in the file name,
if it has one), then upgrade if needed: set `LEAVO_IMAGE` to that exact version first.

```bash
docker compose down
docker compose up -d db
docker compose exec -T db dropdb -U leavo leavo
docker compose exec -T db createdb -U leavo leavo
docker compose exec -T db psql -U leavo -d postgres -c \
  "DO \$\$ BEGIN CREATE ROLE leavo_app NOLOGIN; EXCEPTION WHEN duplicate_object THEN NULL; END \$\$;"
docker compose exec -T db pg_restore --exit-on-error -U leavo -d leavo < leavo-2026-11-26.dump
docker run --rm -v leavo_uploads:/data -v "$PWD":/backup alpine \
  sh -c 'rm -rf /data/* && tar xzf /backup/uploads-2026-11-26.tgz -C /data'
docker compose up -d
```

The `CREATE ROLE` line matters on a **new** server. A dump holds the database but not Postgres
roles, and Leavo's tables grant access to the `leavo_app` role, which Leavo normally creates the
first time it starts. Without it, `pg_restore` stops with `role "leavo_app" does not exist`. On
the server the dump came from, the role already exists and the line does nothing.

Without the original secret key the restore still works, but everyone must sign in again and
unused sign-in codes and email links stop working.

## Check that it's working again

After a restore (or a restore drill), check all of these before you call it done:

- the number of employees, leave requests and balance ledger entries matches the source:

  ```bash
  docker compose exec -T db psql -U leavo -d leavo -c "SELECT
    (SELECT count(*) FROM users) AS users,
    (SELECT count(*) FROM leave_requests) AS requests,
    (SELECT count(*) FROM balance_ledger) AS ledger"
  ```

- three employees' balances match what they were
- one uploaded attachment opens
- an admin can sign in, with an emailed code or the [recovery login](recovery-login.md).

## Restore drills

Rehearse a restore before you go live and then every quarter, on a **temporary** server rather
than the real one. Give it the same size as production, restore last night's copy onto it, run
the checks above, note how long it took, and delete the server the same day (within 8 hours),
since it runs up cost while it exists.

On Lightsail you can also restore from an automatic snapshot: **Snapshots › Create new
instance**, then run `./verify.sh --insecure --ip <its IP>` on it. Snapshots contain `.env` and
the backup keys: never export, copy or share them.
