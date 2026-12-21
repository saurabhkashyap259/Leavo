"""FR-002 / research R1: release-please can cut a release for this workspace.

The cargo-workspace plugin rejected crates that inherit `version.workspace = true`
("invalid [package.version]"), so the first release never happened. The release type is now
`simple`, with the versions in Cargo.toml and web/package.json bumped through extra-files.
"""

import json
import re

MARKER = "# x-release-please-version"


def load_config(repo_root):
    return json.loads((repo_root / "release-please-config.json").read_text())


def test_no_cargo_workspace_plugin(repo_root):
    plugins = load_config(repo_root).get("plugins", [])
    names = [p if isinstance(p, str) else p.get("type") for p in plugins]
    assert "cargo-workspace" not in names


def test_release_type_is_simple(repo_root):
    package = load_config(repo_root)["packages"]["."]
    assert package["release-type"] == "simple"
    assert package.get("include-component-in-tag") is False
    assert package.get("changelog-path") == "CHANGELOG.md"


def test_extra_files_bump_cargo_and_web_versions(repo_root):
    extra = load_config(repo_root)["packages"]["."].get("extra-files", [])
    assert {"type": "generic", "path": "Cargo.toml"} in extra
    assert {"type": "json", "path": "web/package.json", "jsonpath": "$.version"} in extra


def test_workspace_version_line_has_the_marker(repo_root):
    lines = (repo_root / "Cargo.toml").read_text().splitlines()
    version_lines = [l for l in lines if re.match(r'^version\s*=\s*"', l)]
    assert len(version_lines) == 1, "expected exactly one top-level version line (the workspace one)"
    assert version_lines[0].rstrip().endswith(MARKER)


def test_manifest_is_a_release_version_from_0_1_0_on(repo_root):
    """The manifest holds the last released version: 0.1.0 or later, bumped by each release PR."""
    manifest = json.loads((repo_root / ".release-please-manifest.json").read_text())
    assert list(manifest) == ["."]
    version = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", manifest["."])
    assert version, f"{manifest['.']!r} is not X.Y.Z"
    assert tuple(map(int, version.groups())) >= (0, 1, 0)


def test_versions_agree(repo_root):
    manifest = json.loads((repo_root / ".release-please-manifest.json").read_text())["."]
    cargo = re.search(r'^version\s*=\s*"([^"]+)"', (repo_root / "Cargo.toml").read_text(), re.M)
    web = json.loads((repo_root / "web" / "package.json").read_text())["version"]
    assert cargo and cargo.group(1) == manifest
    assert web == manifest


def test_release_as_only_pins_the_first_release(repo_root):
    """`release-as` exists only to cut the first release as the manifest's version (no tag yet).

    The manifest names the last released version, so without the pin release-please would bump
    past 0.1.0. After v0.1.0 is tagged the pin must be removed, or every release would be 0.1.0.
    """
    package = json.loads((repo_root / "release-please-config.json").read_text())["packages"]["."]
    manifest = json.loads((repo_root / ".release-please-manifest.json").read_text())["."]
    if "release-as" in package:
        assert package["release-as"] == manifest == "0.1.0"
    else:
        assert manifest != "0.1.0" or (repo_root / "CHANGELOG.md").exists(), (
            "first release not cut yet: pin it with release-as"
        )


# Workspace crates are path packages, so their Cargo.lock entries have no `source` key.
# release-please's TOML updater accepts this filter; a name filter (`@.name == ...`) matches nothing.
CARGO_LOCK_PATH = "$.package[?(!@.source)].version"


def test_extra_files_bump_the_workspace_crates_in_cargo_lock(repo_root):
    """Without this, every release leaves Cargo.lock behind and `cargo --locked` fails."""
    extra = load_config(repo_root)["packages"]["."].get("extra-files", [])
    assert {"type": "toml", "path": "Cargo.lock", "jsonpath": CARGO_LOCK_PATH} in extra


def test_cargo_lock_workspace_versions_agree(repo_root):
    import tomllib

    manifest = json.loads((repo_root / ".release-please-manifest.json").read_text())["."]
    lock = tomllib.loads((repo_root / "Cargo.lock").read_text())
    workspace = {p["name"]: p["version"] for p in lock["package"] if "source" not in p}
    assert workspace, "no workspace crates found in Cargo.lock"
    stale = {name: v for name, v in workspace.items() if v != manifest}
    assert not stale, f"Cargo.lock lags the release {manifest}: {stale}"


def test_changelog_lists_each_change_once_per_release(repo_root):
    """Merge commits made release-please list a PR twice (its merge commit and its own commit).
    The repository now squash-merges with the PR title, so each release lists a change once."""
    duplicates = []
    for section in re.split(r"^## ", (repo_root / "CHANGELOG.md").read_text(), flags=re.M)[1:]:
        version = section.split("]", 1)[0].lstrip("[")
        entries = re.findall(r"^\* (.+?) \(\[[0-9a-f]{7}\]", section, flags=re.M)
        duplicates += [f"{version}: {e}" for e in set(entries) if entries.count(e) > 1]
    assert not duplicates, f"listed more than once: {sorted(duplicates)}"
