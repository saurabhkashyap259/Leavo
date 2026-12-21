# Contract: Release pipeline (upstream and company fork)

**Files**: `.github/workflows/release.yml`, `release-please-config.json`, `.release-please-manifest.json`, `.github/workflows/demo-reset.yml`, `.github/workflows/docs.yml`
**Requirements**: FR-001 to FR-007 · **Research**: R1 to R6

## Constant

```
UPSTREAM = saurabhkashyap259/Leavo        # compared with ${{ github.repository }}
```

## Triggers and jobs (`release.yml`)

| Event | Repository | Jobs that run | Result |
|-------|------------|---------------|--------|
| push to `main` | upstream | `release-please` | Opens or updates the release PR, or (when the release PR is merged) creates tag `vX.Y.Z` and the GitHub release |
| `release-please` reports `release_created == 'true'` | upstream | `image` (version = release-please `version`) | `ghcr.io/saurabhkashyap259/leavo:{X.Y.Z, X.Y, X}`; compose and `env.example` attached to the release |
| push of tag `v*` | fork (or upstream, by hand) | `image` (version = `${GITHUB_REF_NAME#v}`) | `ghcr.io/<lowercase owner>/leavo:{X.Y.Z, X.Y, X}`. No release assets are attached when there's no GitHub release in that repository. |
| push to `main` | fork | nothing in `release.yml` | the fork never cuts releases |

## `image` job: inputs, steps and outputs

**Inputs**: `VERSION` (X.Y.Z, without `v`) and `GITHUB_REPOSITORY`.

Steps, in order:
1. `IMAGE=ghcr.io/$(echo "$GITHUB_REPOSITORY" | tr '[:upper:]' '[:lower:]')`, written to `$GITHUB_ENV`. **No later step may build an image reference from `github.repository` directly.**
2. Build for `linux/amd64,linux/arm64` with provenance and SBOM. Push the tags `VERSION`, `MAJOR.MINOR` and `MAJOR`.
3. `cosign sign --yes "$IMAGE@$DIGEST"`.
4. Trivy scan of `"$IMAGE@$DIGEST"`, severities CRITICAL and HIGH, ignore-unfixed. The CRITICAL gate (exit code 1) runs next; only then is the report uploaded as SARIF, and only in public repositories (code scanning in a private repository needs a paid add-on).
5. Only when a GitHub release exists for the tag: `sed` the compose image to `"$IMAGE:$MAJOR"` and upload `docker-compose.yml` and `.env.example` as `env.example` (GitHub renames dot-file assets to `default.*`).

**Outputs**: image digest; signed tags; SARIF report.

**Permissions**: `contents: write`, `packages: write`, `id-token: write`, `security-events: write`.

## release-please configuration

```jsonc
// release-please-config.json
{
  "packages": {
    ".": {
      "release-type": "simple",
      "package-name": "leavo",
      "changelog-path": "CHANGELOG.md",
      "include-component-in-tag": false,
      "extra-files": [
        { "type": "generic", "path": "Cargo.toml" },
        { "type": "json", "path": "web/package.json", "jsonpath": "$.version" }
      ]
    }
  }
  // no "plugins": ["cargo-workspace"]
}
```

```toml
# Cargo.toml
[workspace.package]
version = "0.1.0" # x-release-please-version
license = "MIT"
```

## Upstream-only workflows

| Workflow | Job condition |
|----------|---------------|
**The rule (FR-005)**: every job in every workflow carries `if: github.repository == 'saurabhkashyap259/Leavo'` (combined with any other condition), **except** the allow-list:
- all jobs in `ci.yml`
- `release.yml › image`.

Jobs guarded today:

| Workflow | Job condition |
|----------|---------------|
| `release.yml › release-please` | `github.repository == 'saurabhkashyap259/Leavo'` |
| `demo-reset.yml` (every job) | `github.repository == 'saurabhkashyap259/Leavo'` |
| `docs.yml` (every job) | `github.repository == 'saurabhkashyap259/Leavo'` |

To make the fork the main repository (research R19), change the constant `UPSTREAM` in the workflows and in `test_workflows.py`.

## Fork protections (FR-006, FR-006a)

- **Branch ruleset on `main`**: no force-push and no deletion. Changes arrive only as a fast-forward push of upstream's `main` (the company copy is private, so it isn't a GitHub fork and has no "Sync fork").
- **Tag ruleset on `v*`**: only repository admins (the operator and the backup admin) may create tags; updating and deleting are blocked.
- **Before deploying `vX.Y.Z`**:
  - `git rev-parse vX.Y.Z^{commit}` is the same in both repositories
  - `cosign verify ghcr.io/aktivolabs/leavo:X.Y.Z --certificate-identity-regexp '^https://github.com/aktivolabs/Leavo/\.github/workflows/release\.yml@refs/tags/v' --certificate-oidc-issuer https://token.actions.githubusercontent.com` passes (FR-004a).

## Vulnerability gate (FR-004)

| Finding | Deploy? | Record |
|---------|---------|--------|
| CRITICAL, fix available | No | Fix upstream, then release again |
| CRITICAL, no fix (shown by `ignore-unfixed`) | Yes, with a note | Upstream issue |
| CRITICAL accepted by exception | Only with a written acceptance from the maintainer and the operator: reason and target date | Upstream issue labelled `security-exception` |
| HIGH | Yes | Upstream issue; fixed in a later release |

## First release gate (FR-002a)

v0.1.0 is accepted when:
- the upstream release has `docker-compose.yml` and `env.example` attached
- `:0.1.0`, `:0.1` and `:0` exist for linux/amd64 and linux/arm64 under both `saurabhkashyap259` and `aktivolabs`
- both builds pass `cosign verify`
- Trivy has no unfixed CRITICAL findings
- `upgrade-test` logs `no previous release yet; skipping` and succeeds.

## Update check

`crates/api/src/releases.rs`:

```rust
pub const LATEST_RELEASE_URL: &str =
    "https://api.github.com/repos/saurabhkashyap259/Leavo/releases/latest";
```

The response handling (`tag_name`, leading `v` removed) is unchanged. No new environment variable is added.

## Checks the tests enforce

- `release-please-config.json` has no `cargo-workspace` plugin, and its `extra-files` cover `Cargo.toml` and `web/package.json`.
- The `[workspace.package] version` line carries `x-release-please-version`.
- `release.yml` triggers on `push` of `main` and of `v*` tags. `release-please` has the upstream guard. `image` runs on `release_created` or a `v*` tag ref. The first step of `image` writes a lowercased `IMAGE`.
- Every job in every file in `.github/workflows/` has the upstream guard, except `ci.yml` jobs and `release.yml › image`.
- `LATEST_RELEASE_URL` names `saurabhkashyap259/Leavo`.
- No tracked file except `CHANGELOG.md` contains `leavo-hq`.
- `LICENSE` is MIT. `[workspace.package] license = "MIT"`; every crate has `license.workspace = true`; `web/package.json` `license` is `"MIT"`.
