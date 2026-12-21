# Run from your own fork

Organisations can run Leavo from their own copy of this repository, so their builds come from an
account they control. The copy stays identical to upstream: it only ever receives upstream's
`main` and release tags, and each release tag pushed to it builds, signs and scans the copy's own
image (`ghcr.io/<owner>/leavo`). Releases themselves are cut only upstream; in a copy, only CI
and that tag-triggered image build run. The steps for each release are in
[Upgrade](upgrade.md#if-you-run-your-own-fork).

## A public fork or a private copy

A **public fork** is the simplest: press **Fork** on GitHub, and bring releases in with
**Sync fork**. Its image can be public, so the server pulls it without signing in.

GitHub doesn't let a fork of a public repository be private. If your organisation needs the
repository private, make a **private copy** instead. It's an ordinary repository, not a fork:

```bash
gh repo create <owner>/Leavo --private
git remote add company https://github.com/<owner>/Leavo.git
git push company origin/main:main
```

What changes with a private copy:

- **Syncing**: there's no **Sync fork** button. Push upstream's `main` instead (see
  [Upgrade](upgrade.md#if-you-run-your-own-fork)); the branch rule that blocks force-pushes makes
  sure it only fast-forwards.
- **The image is private.** The first tag push creates `ghcr.io/<owner>/leavo` as a private
  package. Check its **Package settings** link it to the repository. The server then pulls with
  a read-only token: a classic personal access token with only the `read:packages` scope, ideally
  from a bot account that is a member of the organisation, not a person's own account. Store it in
  the password manager and put it on the server as shown in the
  [Lightsail guide](../install/lightsail.md#3-install-leavo). Rotate it before it expires
  ([Secret rotation](secret-rotation.md)).
- **Actions minutes**: builds in a private repository count against the organisation's Actions
  minutes, and run on smaller runners than public ones (2 CPUs, about 14 GB of free disk). A
  release build takes about an hour on a public repository and longer on a private one, mostly
  compiling for arm64 under emulation.
- **Signatures**: keyless signing records each signature in Sigstore's public transparency log,
  which shows the repository's name and the workflow that signed it. The code stays private.

## Making the fork the main repository

If the upstream repository stops being available, the fork can take over cutting releases.
Decide this deliberately (for example the person who runs Leavo plus whoever owns its budget),
then in the fork:

1. Change the upstream name, `saurabhkashyap259/Leavo`, to the fork's (`<owner>/Leavo`) everywhere
   it's used as the guard:
   - the `UPSTREAM` constant in `scripts/tests/test_workflows.py`
   - every `if: github.repository == '…'` in `.github/workflows/` (release, demo reset, docs)
2. Point the update check at the fork: `LATEST_RELEASE_URL` in `crates/api/src/releases.rs`
   (and its unit test), so instances look for the fork's releases.
3. Turn on scheduled workflows if you want them (Actions › enable).
4. Open a pull request in the fork. CI's workflow test fails until every guard matches, so a
   missed one can't slip through.

From the next merge, release-please opens release pull requests in the fork, and merging one
publishes the fork's GitHub release and image.
