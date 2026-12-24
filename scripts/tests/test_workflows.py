"""FR-003 to FR-005 / research R2-R4 / contracts/release-pipeline.md.

The company fork (aktivolabs/Leavo) runs only CI and the tag-triggered image build. Every other
job in every workflow must be limited to the upstream repository, including jobs added later.
To make the fork the main repository (research R19), change UPSTREAM here and in the workflows.
"""

import re

import pytest

from conftest import load_yaml

UPSTREAM = "saurabhkashyap259/Leavo"
GUARD = f"github.repository == '{UPSTREAM}'"
# (workflow file, job id) pairs that may run in the fork; "*" means every job in the file.
ALLOW = {("ci.yml", "*"), ("release.yml", "image")}


def workflows(repo_root):
    files = sorted((repo_root / ".github" / "workflows").glob("*.yml"))
    assert files, "no workflows found"
    return files


def triggers(doc):
    # PyYAML reads the bare key `on` as the boolean True.
    return doc.get("on", doc.get(True))


def allowed(file_name, job_id):
    return (file_name, "*") in ALLOW or (file_name, job_id) in ALLOW


def test_every_other_job_is_limited_to_upstream(repo_root):
    missing = []
    for path in workflows(repo_root):
        for job_id, job in load_yaml(path)["jobs"].items():
            if allowed(path.name, job_id):
                continue
            if GUARD not in str(job.get("if", "")):
                missing.append(f"{path.name} › {job_id}")
    assert not missing, f"jobs without the upstream guard: {missing}"


def release(repo_root):
    return load_yaml(repo_root / ".github" / "workflows" / "release.yml")


def test_release_runs_on_main_and_on_version_tags(repo_root):
    push = triggers(release(repo_root))["push"]
    assert "main" in push.get("branches", [])
    assert "v*" in push.get("tags", [])


def test_image_runs_for_a_new_release_or_a_tag_push(repo_root):
    cond = re.sub(r"\s+", " ", str(release(repo_root)["jobs"]["image"]["if"]))
    assert "always()" in cond, "a skipped release-please job must not block the image job"
    assert re.search(r"needs\.release-please\.outputs\.\w+ == 'true'", cond)
    assert "startsWith(github.ref, 'refs/tags/v')" in cond


def image_steps(repo_root):
    return release(repo_root)["jobs"]["image"]["steps"]


def step_text(step):
    return str(step.get("run", "")) + str(step.get("with", "")) + str(step.get("uses", ""))


def test_image_name_is_lowercased_before_use(repo_root):
    job = release(repo_root)["jobs"]["image"]
    assert "github.repository" not in str(job.get("env", {}).get("IMAGE", "")), (
        "IMAGE must not be taken from github.repository unchanged (Leavo has a capital L)"
    )
    steps = image_steps(repo_root)
    setters = [
        i for i, s in enumerate(steps)
        if "${GITHUB_REPOSITORY,,}" in str(s.get("run", "")) and "GITHUB_ENV" in str(s.get("run", ""))
    ]
    assert setters, "a step must export IMAGE=ghcr.io/${GITHUB_REPOSITORY,,} to GITHUB_ENV"
    users = [
        i for i, s in enumerate(steps)
        if "IMAGE" in step_text(s) and i not in setters
    ]
    assert users and min(users) > setters[0], "IMAGE must be set before any step uses it"


def test_critical_findings_fail_the_build(repo_root):
    gates = [
        s for s in image_steps(repo_root)
        if "trivy-action" in str(s.get("uses", ""))
        and str(s.get("with", {}).get("severity")) == "CRITICAL"
    ]
    assert gates, "a Trivy step must scan for CRITICAL findings only"
    gate = gates[0]["with"]
    assert str(gate.get("ignore-unfixed")).lower() == "true"
    assert str(gate.get("exit-code")) == "1"


def test_operator_files_are_attached_only_upstream(repo_root):
    attach = [s for s in image_steps(repo_root) if "gh release upload" in str(s.get("run", ""))]
    assert attach, "the release must get docker-compose.yml and .env.example"
    assert GUARD in str(attach[0].get("if", ""))


def test_release_assets_are_uploaded_without_a_leading_dot(repo_root):
    """GitHub renames a dot-file asset (``.env.example`` becomes ``default.env.example``).

    The install docs download the asset by name, so the uploaded name must survive as is.
    v0.1.1 shipped ``default.env.example`` and the documented URL returned 404.
    """
    attach = [s for s in image_steps(repo_root) if "gh release upload" in str(s.get("run", ""))]
    assert attach
    upload = next(
        line for line in str(attach[0]["run"]).splitlines() if "gh release upload" in line
    )
    files = [w for w in upload.split()[4:] if not w.startswith("-")]
    names = [f.rsplit("/", 1)[-1] for f in files]
    assert "env.example" in names, names
    assert not [n for n in names if n.startswith(".")], names


DOCS_WITH_DOWNLOADS = ["README.md", "docs/book/src/quickstart.md", "docs/book/src/install/lightsail.md"]


@pytest.mark.parametrize("doc", DOCS_WITH_DOWNLOADS)
def test_docs_download_the_env_file_by_its_asset_name(repo_root, doc):
    text = (repo_root / doc).read_text()
    assert "/env.example" in text, f"{doc} must download the release's env.example"
    assert "/.env.example" not in text, f"{doc} uses a release URL GitHub never serves"


def test_tag_builds_take_the_version_from_the_tag(repo_root):
    text = str(image_steps(repo_root))
    assert "github.ref_name" in text or "GITHUB_REF_NAME" in text


@pytest.mark.parametrize("name", ["demo-reset.yml", "docs.yml"])
def test_upstream_only_workflows_exist(repo_root, name):
    assert (repo_root / ".github" / "workflows" / name).is_file()


def test_trivy_action_is_pinned_to_a_commit(repo_root):
    """trivy-action is pinned by commit SHA, never by tag.

    Its tags have been re-pointed before (a 2026 supply-chain incident) and later removed, which
    broke the v0.1.0 image build. A SHA can't move; Renovate updates it with the `# vX.Y.Z` comment.
    """
    text = (repo_root / ".github" / "workflows" / "release.yml").read_text()
    uses = re.findall(r"uses:\s*aquasecurity/trivy-action@(\S+)(.*)", text)
    assert len(uses) == 2
    for ref, comment in uses:
        assert re.fullmatch(r"[0-9a-f]{40}", ref), f"trivy-action@{ref} is not a commit SHA"
        assert re.search(r"#\s*v\d+\.\d+\.\d+", comment), "add the version as a `# vX.Y.Z` comment"


def test_rust_ci_fits_a_private_repository_runner(repo_root):
    """Private repositories get smaller runners (about 14 GB of free disk).

    A cold `cargo clippy` + `cargo test` with full debug info filled the disk in the private
    company copy (the linker failed with 3 MB left). Building without debug info keeps it well
    inside; panics still report their file and line.
    """
    ci = load_yaml(repo_root / ".github" / "workflows" / "ci.yml")
    env = {**ci.get("env", {}), **ci["jobs"]["rust"].get("env", {})}
    assert str(env.get("CARGO_PROFILE_DEV_DEBUG")) == "0", env


def test_critical_gate_does_not_depend_on_the_sarif_upload(repo_root):
    """The CRITICAL gate (FR-004) must run even where code scanning isn't available.

    In the private company copy, code scanning is off (it needs a paid add-on), so uploading the
    SARIF report failed, and the gate after it was skipped: the image was pushed unscanned. The
    gate now runs first, and the upload runs only in public repositories.
    """
    steps = image_steps(repo_root)
    names = [s.get("name", s.get("uses", "")) for s in steps]
    gate = next(i for i, s in enumerate(steps) if "CRITICAL findings" in str(s.get("name", "")))
    upload = next(i for i, s in enumerate(steps) if "upload-sarif" in str(s.get("uses", "")))
    assert gate < upload, names
    assert "github.event.repository.private" in str(steps[upload].get("if", "")), steps[upload]


def test_rust_ci_refuses_a_stale_cargo_lock(repo_root):
    """CI must build with the committed Cargo.lock, so a lock that lags Cargo.toml fails the PR."""
    steps = load_yaml(repo_root / ".github" / "workflows" / "ci.yml")["jobs"]["rust"]["steps"]
    runs = [s.get("run", "") for s in steps]
    for command in ("cargo clippy", "cargo test"):
        matching = [r for r in runs if r.startswith(command)]
        assert matching, f"no `{command}` step in the rust job"
        assert all("--locked" in r for r in matching), f"`{command}` must pass --locked"


def test_kit_smoke_reports_what_holds_ports_80_and_443_first(repo_root):
    """The kit smoke test publishes Caddy on the runner's 80 and 443. Some runners already have
    one of them taken; a step before the smoke test must name the process and fail clearly."""
    steps = load_yaml(repo_root / ".github" / "workflows" / "ci.yml")["jobs"]["deploy-kit"]["steps"]
    runs = [s.get("run", "") for s in steps]
    smoke = next(i for i, r in enumerate(runs) if "lightsail_kit_smoke.sh" in r)
    check = [i for i, r in enumerate(runs) if "ss -" in r and ":80" in r and ":443" in r]
    assert check, "no step checks ports 80 and 443 before the kit smoke test"
    assert check[0] < smoke, "the port check must run before the kit smoke test"
    assert "exit 1" in runs[check[0]], "a busy port must fail the step with a clear message"


def _port_check_step(repo_root):
    steps = load_yaml(repo_root / ".github" / "workflows" / "ci.yml")["jobs"]["deploy-kit"]["steps"]
    return next(s["run"] for s in steps if "ss -" in s.get("run", "") and ":443" in s.get("run", ""))


# Real `ss -Htlnp` lines. GitHub runners can run an outbound proxy on 127.0.0.2:443; the smoke
# test publishes Caddy on 127.0.0.1 only, so that listener is harmless and must not fail the step.
PROXY = 'LISTEN 0 4096 127.0.0.2:443 0.0.0.0:* users:(("outbound-proxy",pid=2165,fd=4))'


@pytest.mark.parametrize(
    ("listeners", "busy"),
    [
        ([], False),
        ([PROXY], False),
        (['LISTEN 0 511 0.0.0.0:443 0.0.0.0:* users:(("nginx",pid=10,fd=6))'], True),
        (['LISTEN 0 511 127.0.0.1:80 0.0.0.0:* users:(("python3",pid=11,fd=3))'], True),
        (['LISTEN 0 511 *:80 *:* users:(("apache2",pid=12,fd=4))'], True),
        (['LISTEN 0 511 [::]:443 [::]:* users:(("caddy",pid=13,fd=7))'], True),
        ([PROXY, 'LISTEN 0 511 0.0.0.0:80 0.0.0.0:* users:(("nginx",pid=10,fd=6))'], True),
    ],
)
def test_port_check_fails_only_on_listeners_that_block_loopback(repo_root, tmp_path, listeners, busy):
    """Run the workflow's port-check step with stubbed sudo/ss, ps and docker."""
    import subprocess

    out = tmp_path / "ss.out"
    out.write_text("".join(f"{line}\n" for line in listeners))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stubs = {"sudo": f'[ "$1" = ss ] && cat "{out}"\n', "ps": "true\n", "docker": "true\n"}
    for name, body in stubs.items():
        (bin_dir / name).write_text("#!/usr/bin/env bash\n" + body)
        (bin_dir / name).chmod(0o755)
    result = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", _port_check_step(repo_root)],
        env={"PATH": f"{bin_dir}:/usr/bin:/bin"},
        capture_output=True,
        text=True,
    )
    assert (result.returncode != 0) == busy, result.stdout + result.stderr
