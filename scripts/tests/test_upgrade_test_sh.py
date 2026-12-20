"""scripts/ci/upgrade_test.sh picks the newest release whose image was actually published.

v0.1.0 was tagged but its image build failed, so "the latest release" isn't enough: the test
must fall back to an older release with an image, or skip when there is none.
"""

import os
import stat
import subprocess

import pytest


def _stub(path, body):
    path.write_text("#!/usr/bin/env bash\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _run(repo_root, tmp_path, tags, published):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _stub(bin_dir / "gh", "printf '%s\\n' " + " ".join(tags) + "\n" if tags else "exit 0\n")
    images = " ".join(f"ghcr.io/owner/leavo:{v}" for v in published)
    _stub(
        bin_dir / "docker",
        'if [[ "$1 $2" == "manifest inspect" ]]; then\n'
        f'  for i in {images}; do [[ "$3" == "$i" ]] && exit 0; done\n'
        "  exit 1\n"
        "fi\n"
        "exit 0\n",
    )
    env = {
        **os.environ,
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "GITHUB_REPOSITORY": "Owner/Leavo",
        "UPGRADE_TEST_PICK_ONLY": "1",
    }
    env.pop("PREV_IMAGE", None)
    return subprocess.run(
        ["bash", str(repo_root / "scripts" / "ci" / "upgrade_test.sh")],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_uses_the_newest_release_with_an_image(repo_root, tmp_path):
    r = _run(repo_root, tmp_path, ["v0.2.0", "v0.1.1"], ["0.2.0", "0.1.1"])
    assert r.returncode == 0, r.stderr
    assert "upgrade-test: previous release ghcr.io/owner/leavo:0.2.0" in r.stdout


def test_skips_a_release_whose_image_was_never_published(repo_root, tmp_path):
    r = _run(repo_root, tmp_path, ["v0.1.1", "v0.1.0"], ["0.1.1"])
    assert r.returncode == 0, r.stderr
    assert "upgrade-test: previous release ghcr.io/owner/leavo:0.1.1" in r.stdout


@pytest.mark.parametrize(
    "tags, published",
    [([], []), (["v0.1.0"], [])],
    ids=["no releases", "only an imageless release"],
)
def test_skips_when_no_release_has_an_image(repo_root, tmp_path, tags, published):
    r = _run(repo_root, tmp_path, tags, published)
    assert r.returncode == 0, r.stderr
    assert "upgrade-test: no previous release yet; skipping" in r.stdout
    assert "previous release ghcr" not in r.stdout
