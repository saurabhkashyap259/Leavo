"""FR-001 / research R6: the project is MIT-licensed, and every package says so."""

import json
import tomllib

COPYRIGHT = "Copyright (c) 2026 Saurabh Kashyap"


def test_licence_file_is_mit(repo_root):
    licence = repo_root / "LICENSE"
    assert licence.is_file(), "LICENSE is missing"
    text = licence.read_text()
    assert text.startswith("MIT License"), "LICENSE must be the MIT licence"
    assert COPYRIGHT in text
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in text, "LICENSE must hold the full MIT text"


def test_workspace_declares_mit(repo_root):
    cargo = tomllib.loads((repo_root / "Cargo.toml").read_text())
    assert cargo["workspace"]["package"].get("license") == "MIT"


def test_every_crate_inherits_the_licence(repo_root):
    crates = sorted((repo_root / "crates").glob("*/Cargo.toml"))
    assert crates, "no crates found"
    for manifest in crates:
        package = tomllib.loads(manifest.read_text())["package"]
        assert package.get("license") == {"workspace": True}, (
            f"{manifest.relative_to(repo_root)} must set license.workspace = true"
        )


def test_web_package_is_mit(repo_root):
    package = json.loads((repo_root / "web" / "package.json").read_text())
    assert package.get("license") == "MIT"


def test_readme_has_a_licence_section(repo_root):
    readme = (repo_root / "README.md").read_text()
    assert "## Licence" in readme
    section = readme.split("## Licence", 1)[1].split("\n## ", 1)[0]
    assert "MIT" in section
    assert "To be decided" not in readme and "to be decided" not in readme
