"""Shared helpers for the tooling tests in scripts/tests."""

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def repo_root() -> Path:
    """The repository root, whatever directory pytest was started from."""
    return REPO_ROOT


def load_yaml(path: Path):
    """Parse a YAML file. Imported lazily so tests that don't need PyYAML still run without it."""
    import yaml

    return yaml.safe_load(path.read_text())
