"""Research R5: the placeholder organisation `leavo-hq` is gone from everything that ships.

Planning documents (specs/, future-tasks/) and the CHANGELOG may still mention it as history.
"""

import subprocess

EXCLUDED_PREFIXES = ("specs/", "future-tasks/")
EXCLUDED_FILES = {"CHANGELOG.md", "scripts/tests/test_no_placeholders.py"}


def tracked_files(repo_root):
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=repo_root, capture_output=True, check=True
    ).stdout.decode()
    return [f for f in out.split("\0") if f]


def test_no_leavo_hq_in_shipped_files(repo_root):
    hits = []
    for name in tracked_files(repo_root):
        if name in EXCLUDED_FILES or name.startswith(EXCLUDED_PREFIXES):
            continue
        path = repo_root / name
        if not path.is_file():
            continue
        try:
            text = path.read_text()
        except UnicodeDecodeError:
            continue
        if "leavo-hq" in text:
            hits.append(name)
    assert not hits, f"leavo-hq still referenced in: {hits}"


def test_compose_defaults_to_the_upstream_image(repo_root):
    compose = (repo_root / "docker-compose.yml").read_text()
    assert "${LEAVO_IMAGE:-ghcr.io/saurabhkashyap259/leavo:0}" in compose


def test_upgrade_test_takes_the_registry_from_the_repository(repo_root):
    script = (repo_root / "scripts" / "ci" / "upgrade_test.sh").read_text()
    line = next(l for l in script.splitlines() if l.startswith("REGISTRY_IMAGE="))
    assert "GITHUB_REPOSITORY" in line
    assert "no previous release yet; skipping" in script
