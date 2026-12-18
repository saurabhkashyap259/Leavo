# Run from your own fork

Organisations can run Leavo from a fork of this repository, so their builds come from an account
they control. The fork stays identical to upstream: it receives code only by **Sync fork**, and
each release tag pushed to it builds, signs and scans the fork's own image
(`ghcr.io/<owner>/leavo`). Releases themselves are cut only upstream; in a fork, only CI and that
tag-triggered image build run. The steps for each release are in [Upgrade](upgrade.md#if-you-run-your-own-fork).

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
