# Upgrade

Leavo follows semantic versioning. The Compose file pins the **major** version
(`ghcr.io/saurabhkashyap259/leavo:0`), so pulling brings minor and patch releases only.

## Plan the window

- Upgrade **outside working hours** (for example after 20:00 local time, or at a weekend), so
  nobody is mid-request.
- Tell people at least **one working day** ahead, in the channel they already read for company
  announcements.
- Keep the planned interruption to **15 minutes** or less. A normal upgrade takes a minute or two.
- An urgent security fix or recovery from an outage can happen at any time. Give as much notice
  as you can and tell your HR admin.

A notice you can copy:

> **Leavo maintenance: [day, date], [start time] to [start + 15 min]**
> Leavo will be unavailable for up to 15 minutes while we upgrade it to version [X.Y.Z].
> Please submit or approve anything urgent before then. Nothing you've already entered is
> affected. Questions: [contact].

## If you run your own fork

If your organisation builds its own image from a fork of this repository:

1. Bring upstream's `main` across. It must fast-forward: your copy's `main` holds no changes of
   its own.
   - A public fork: on GitHub, **Sync fork**.
   - A [private copy](fork.md#a-public-fork-or-a-private-copy): push it.

     ```bash
     git fetch origin && git push company origin/main:main
     ```
2. Push the release tag to your fork, and check that it points at the same commit as upstream:

   ```bash
   git fetch origin --tags && git push company vX.Y.Z
   git ls-remote origin 'refs/tags/vX.Y.Z*'
   git ls-remote company 'refs/tags/vX.Y.Z*'   # must print the same commit(s)
   ```

3. Wait for your fork's `release` workflow. Then check the image's signature before using it:

   ```bash
   cosign verify ghcr.io/<owner>/leavo:X.Y.Z \
     --certificate-identity-regexp '^https://github.com/<owner>/Leavo/\.github/workflows/release\.yml@refs/tags/v' \
     --certificate-oidc-issuer https://token.actions.githubusercontent.com
   ```

4. Look at the vulnerability scan in the run. The build already fails on an unfixed **critical**
   finding. Deploy past one only if the maintainer and the operator agree in writing, with a
   reason and a date for the fix. **High** findings can be deployed; note them in an issue so a
   later release fixes them.

Admin › Instance checks the upstream releases, so it may say a newer version is available
before your fork has built it. That's expected, and it's your cue to sync.

## Upgrade

1. **Back up first**: database, uploads and `.env` ([how](backup-restore.md)). With the
   [Lightsail kit](../install/lightsail.md): `./backup.sh --label pre-upgrade`.
2. Read the release notes' *Upgrading* section.
3. Pull and restart:

   ```bash
   docker compose pull
   docker compose up -d
   ```

4. Check it. With the Lightsail kit, run `./verify.sh`; every line should say `PASS`. Otherwise
   open **Admin › Instance**: it shows the new version and `… applied, 0 pending` migrations.
5. Only then tell people the upgrade is finished.

On start Leavo takes a database lock, applies each pending migration in its own transaction and
only then serves traffic. If a migration fails it is rolled back, the log says
`migration <version> failed: <reason>`, the process exits and `/readyz` keeps failing — nothing
is left half-migrated. Fix the cause (often disk space or permissions) and start again, or
roll back as below.

## Roll back

**Downgrades are not supported.** An older image refuses to start on a database migrated by a
newer one. Going back means restoring the copy taken before the upgrade.

**Before you've announced that the upgrade is finished**, nobody has used the new version, so
rolling back loses nothing:

1. Set `LEAVO_IMAGE` in `.env` to the previous exact version, for example `…/leavo:0.1.2`.
2. `docker compose down`
3. Restore the `pre-upgrade` copy ([how](backup-restore.md#restore)).
4. `docker compose up -d`, then check it again (`./verify.sh`).

**After people have used the new version**, a rollback would erase what they entered since.
Instead, **fix forward**: report the problem and upgrade to a corrected release. Roll back only
if your HR admin agrees, and send a notice listing what was entered since the upgrade and must
be entered again.

Every release is tested by upgrading a database from the previous release and checking that
balances are unchanged.
