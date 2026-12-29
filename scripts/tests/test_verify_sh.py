"""contracts/network-surface.md › verify.sh: checks after a deploy or upgrade.

curl, openssl and docker are replaced by stubs on PATH, steered by environment variables, so
each check can be made to pass or fail without a server.
"""

import os
import stat
import subprocess
import textwrap

import pytest

SECRETS = {
    "DB_PASSWORD": "db-secret-9f1c",
    "LEAVO_SECRET_KEY": "signing-secret-" + "a" * 50,
    "SMTP_URL": "smtps://user:smtp-secret-77@email.example:465",
    "LEAVO_METRICS_TOKEN": "metrics-secret-31",
}

CURL = r'''#!/usr/bin/env bash
# Stub curl: answers from STUB_* variables, keyed on the URL.
url="${@: -1}"
out=""; fmt=""
while [[ $# -gt 0 ]]; do
  case "$1" in -o) out="$2"; shift ;; -w) fmt="$2"; shift ;; esac; shift
done
case "$url" in
  https://*/readyz) code="${STUB_READY_CODE:-200}"; body="${STUB_READY_BODY:-ready}" ;;
  https://*/metrics) code="${STUB_METRICS_CODE:-404}"; body="" ;;
  http://leavo.example.test/readyz) code="${STUB_HOST_READY_CODE:-200}"; body="ready" ;;
  http://*/readyz) code="${STUB_IP_READY_CODE:-200}"; body="ready" ;;
  http://*/) code="${STUB_REDIRECT_CODE:-308}"; body="" ;;
  *) code=000 ;;
esac
[[ -n "$out" && "$out" != /dev/null ]] && printf '%s' "$body" > "$out"
redirect="${STUB_REDIRECT_URL-https://leavo.example.test/}"
fmt="${fmt//'%{http_code}'/$code}"; fmt="${fmt//'%{redirect_url}'/$redirect}"
printf '%s' "$fmt"
'''

OPENSSL = r'''#!/usr/bin/env bash
cat >/dev/null
if [[ "$1" == x509 ]]; then exit "${STUB_CERT_EXIT:-0}"; fi
echo "-----BEGIN CERTIFICATE-----"; echo "stub"; echo "-----END CERTIFICATE-----"
'''

DOCKER = r'''#!/usr/bin/env bash
args="$*"
default_ps='[{"Service":"caddy","Publishers":[{"URL":"0.0.0.0","TargetPort":80,"PublishedPort":80},{"URL":"0.0.0.0","TargetPort":443,"PublishedPort":443}]},{"Service":"leavo","Publishers":[{"URL":"","TargetPort":8080,"PublishedPort":0}]},{"Service":"db","Publishers":[{"URL":"","TargetPort":5432,"PublishedPort":0}]}]'
case "$args" in
  "compose ps --format json")
    printf '%s\n' "${STUB_PS:-$default_ps}" ;;
  "compose exec -T leavo leavo --version") echo "leavo ${STUB_VERSION:-0.1.3}" ;;
  *) echo "unexpected docker $args" >&2; exit 99 ;;
esac
'''


def make_exe(path, body):
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


@pytest.fixture
def env_dir(tmp_path, repo_root):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    make_exe(bin_dir / "curl", CURL)
    make_exe(bin_dir / "openssl", OPENSSL)
    make_exe(bin_dir / "docker", DOCKER)
    site = tmp_path / "site"
    site.mkdir()
    lines = [f"{k}={v}" for k, v in SECRETS.items()]
    lines += ["LEAVO_HOST=leavo.example.test", "LEAVO_IMAGE=ghcr.io/example/leavo:0.1"]
    (site / ".env").write_text("\n".join(lines) + "\n")
    return tmp_path


def run(env_dir, repo_root, *args, **stub):
    env = {
        "PATH": f"{env_dir / 'bin'}:{os.environ['PATH']}",
        "LEAVO_DIR": str(env_dir / "site"),
        **{k: str(v) for k, v in stub.items()},
    }
    return subprocess.run(
        ["bash", str(repo_root / "deploy" / "lightsail" / "verify.sh"), "--ip", "203.0.113.10", *args],
        capture_output=True, text=True, env=env,
    )


CHECKS = [
    "readyz", "certificate", "redirect", "ip-readyz", "host-readyz", "metrics", "ports", "version",
]


def test_all_checks_pass(env_dir, repo_root):
    r = run(env_dir, repo_root)
    assert r.returncode == 0, r.stdout + r.stderr
    for name in CHECKS:
        assert f"PASS {name}" in r.stdout


def test_metrics_exposed_fails(env_dir, repo_root):
    r = run(env_dir, repo_root, STUB_METRICS_CODE=200)
    assert r.returncode != 0
    assert "FAIL metrics:" in r.stdout


def test_not_ready_fails(env_dir, repo_root):
    r = run(env_dir, repo_root, STUB_READY_CODE=503, STUB_READY_BODY="not ready")
    assert r.returncode != 0 and "FAIL readyz:" in r.stdout


def test_wrong_redirect_fails(env_dir, repo_root):
    r = run(env_dir, repo_root, STUB_REDIRECT_URL="https://elsewhere.test/")
    assert r.returncode != 0 and "FAIL redirect:" in r.stdout


def test_ip_readyz_redirected_fails(env_dir, repo_root):
    r = run(env_dir, repo_root, STUB_IP_READY_CODE=308)
    assert r.returncode != 0 and "FAIL ip-readyz:" in r.stdout


def test_host_readyz_redirected_fails(env_dir, repo_root):
    # A health check that sends the host name must get "ready" over plain HTTP, not a redirect.
    r = run(env_dir, repo_root, STUB_HOST_READY_CODE=308)
    assert r.returncode != 0 and "FAIL host-readyz:" in r.stdout
    assert "PASS ip-readyz" in r.stdout


def test_published_app_port_fails(env_dir, repo_root):
    ps = '[{"Service":"leavo","Publishers":[{"URL":"0.0.0.0","TargetPort":8080,"PublishedPort":8080}]}]'
    r = run(env_dir, repo_root, STUB_PS=ps)
    assert r.returncode != 0 and "FAIL ports:" in r.stdout and "8080" in r.stdout


def test_ndjson_ps_output_is_understood(env_dir, repo_root):
    ps = (
        '{"Service":"caddy","Publishers":[{"URL":"0.0.0.0","TargetPort":443,"PublishedPort":443}]}\n'
        '{"Service":"db","Publishers":[{"URL":"0.0.0.0","TargetPort":5432,"PublishedPort":5432}]}'
    )
    r = run(env_dir, repo_root, STUB_PS=ps)
    assert "FAIL ports:" in r.stdout and "5432" in r.stdout


def test_version_mismatch_fails(env_dir, repo_root):
    r = run(env_dir, repo_root, STUB_VERSION="0.2.0")
    assert r.returncode != 0 and "FAIL version:" in r.stdout


def test_expiring_certificate_fails(env_dir, repo_root):
    r = run(env_dir, repo_root, STUB_CERT_EXIT=1)
    assert r.returncode != 0 and "FAIL certificate:" in r.stdout


def test_insecure_skips_the_certificate(env_dir, repo_root):
    r = run(env_dir, repo_root, "--insecure", STUB_CERT_EXIT=1)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "SKIP certificate" in r.stdout


def test_never_prints_secrets(env_dir, repo_root):
    for stub in ({}, {"STUB_METRICS_CODE": 200, "STUB_VERSION": "9.9.9"}):
        r = run(env_dir, repo_root, **stub)
        assert "PASS readyz" in r.stdout, "verify.sh must have run"
        for value in SECRETS.values():
            assert value not in r.stdout and value not in r.stderr


def test_unknown_option_is_a_usage_error(env_dir, repo_root):
    r = run(env_dir, repo_root, "--bogus")
    assert r.returncode == 2
