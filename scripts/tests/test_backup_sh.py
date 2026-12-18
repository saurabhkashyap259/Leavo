"""contracts/server-env.md › backup.sh (FR-019 to FR-021a).

docker, date and flock are stubs on PATH. The aws CLI runs inside a container, so its calls show
up as `docker run … <aws-cli image> <service> …` in the docker log.
"""

import os
import stat
import subprocess

import pytest

BACKUP_ENV = {
    "BACKUP_BUCKET": "example-leavo-backups",
    "BACKUP_PREFIX": "leavo",
    "AWS_REGION": "ap-southeast-1",
    "AWS_ACCESS_KEY_ID": "AKIAEXAMPLEKEY12345",
    "AWS_SECRET_ACCESS_KEY": "aws-secret-value-zz9",
    "ALERT_FROM": "leavo@example.test",
    "ALERT_TO": "ops@example.test,second@example.test",
    "METRIC_NAMESPACE": "Leavo/Backup",
}
SECRETS = ["aws-secret-value-zz9", "AKIAEXAMPLEKEY12345", "db-secret-41"]

DOCKER = r'''#!/usr/bin/env bash
printf '%s\n' "$*" >> "$STUB_LOG"
fail() { [[ ",${STUB_FAIL:-}," == *",$1,"* ]]; }
case "$*" in
  "compose exec -T leavo leavo --version")
    fail version && exit 1; echo "leavo ${STUB_VERSION:-0.1.0}" ;;
  "compose exec -T db pg_dump -U leavo -Fc leavo")
    fail dump && { echo "pg_dump: error" >&2; exit 1; }; printf 'PGDMP-fake-dump' ;;
  "compose ps -q leavo") echo "cid-leavo" ;;
  "compose ps -q db") echo "cid-db" ;;
  "inspect -f {{.Config.Image}} cid-db") echo "postgres:18" ;;
  *" --entrypoint tar "*) fail tar && exit 1; printf 'fake-tgz' ;;
  *" s3 cp "*) fail upload && { echo "upload failed" >&2; exit 1; }; true ;;
  *" cloudwatch put-metric-data "*) fail metric && exit 1; true ;;
  *" ses send-email "*) fail email && exit 1; true ;;
  *) echo "unexpected docker $*" >&2; exit 99 ;;
esac
'''

DATE = '#!/usr/bin/env bash\necho "2026-12-18T17:30:05Z"\n'
FLOCK = '#!/usr/bin/env bash\n[[ -n "${STUB_LOCKED:-}" ]] && exit 1; exit 0\n'


def make_exe(path, body):
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


@pytest.fixture
def site(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    make_exe(bin_dir / "docker", DOCKER)
    make_exe(bin_dir / "date", DATE)
    make_exe(bin_dir / "flock", FLOCK)
    leavo = tmp_path / "opt-leavo"
    leavo.mkdir()
    (leavo / ".env").write_text("DB_PASSWORD=db-secret-41\nLEAVO_HOST=leavo.example.test\n")
    (leavo / "backup.env").write_text("".join(f"{k}={v}\n" for k, v in BACKUP_ENV.items()))
    (tmp_path / "tmp").mkdir()
    return tmp_path


def run(site, repo_root, *args, **env):
    full_env = {
        "PATH": f"{site / 'bin'}:{os.environ['PATH']}",
        "LEAVO_DIR": str(site / "opt-leavo"),
        "TMPDIR": str(site / "tmp"),
        "BACKUP_LOCK_FILE": str(site / "backup.lock"),
        "STUB_LOG": str(site / "docker.log"),
        **{k: str(v) for k, v in env.items()},
    }
    result = subprocess.run(
        ["bash", str(repo_root / "deploy" / "lightsail" / "backup.sh"), *args],
        capture_output=True, text=True, env=full_env,
    )
    log = (site / "docker.log").read_text().splitlines() if (site / "docker.log").exists() else []
    return result, log


def index(log, needle):
    return next(i for i, line in enumerate(log) if needle in line)


DUMP_KEY = "s3://example-leavo-backups/leavo/2026/12/18/leavo-db-2026-12-18-v0.1.0.dump"
UPLOADS_KEY = "s3://example-leavo-backups/leavo/2026/12/18/leavo-uploads-2026-12-18-v0.1.0.tgz"


def test_happy_path_order_and_keys(site, repo_root):
    r, log = run(site, repo_root)
    assert r.returncode == 0, r.stdout + r.stderr
    steps = [
        index(log, "leavo --version"),
        index(log, "pg_dump"),
        index(log, "--entrypoint tar"),
        index(log, DUMP_KEY),
        index(log, UPLOADS_KEY),
        index(log, "cloudwatch put-metric-data"),
    ]
    assert steps == sorted(steps)
    metric = log[steps[-1]]
    assert "--namespace Leavo/Backup" in metric and "--metric-name BackupSucceeded" in metric
    assert "--value 1" in metric
    for line in log:
        if " s3 cp " in line:
            assert "--sse AES256" in line
    assert not any("ses send-email" in line for line in log)


def test_uploads_are_read_only_from_the_app_container(site, repo_root):
    _, log = run(site, repo_root)
    tar = log[index(log, "--entrypoint tar")]
    assert "--volumes-from cid-leavo:ro" in tar and "postgres:18" in tar
    assert "-C /data/uploads" in tar


def test_aws_cli_image_is_the_pinned_default(site, repo_root):
    _, log = run(site, repo_root)
    assert "amazon/aws-cli:" in log[index(log, " s3 cp ")]


def test_label(site, repo_root):
    r, log = run(site, repo_root, "--label", "pre-upgrade")
    assert r.returncode == 0
    assert any("leavo-db-2026-12-18-pre-upgrade-v0.1.0.dump" in line for line in log)


@pytest.mark.parametrize("label", ["Pre_Upgrade", "", "x" * 33, "a b"])
def test_bad_label_is_a_usage_error(site, repo_root, label):
    r, log = run(site, repo_root, "--label", label)
    assert r.returncode == 2
    assert not any("pg_dump" in line for line in log)


def test_dry_run_dumps_and_uploads_nothing(site, repo_root):
    r, log = run(site, repo_root, "--dry-run")
    assert r.returncode == 0, r.stderr
    assert DUMP_KEY in r.stdout and UPLOADS_KEY in r.stdout
    assert not any(("pg_dump" in l) or (" s3 cp " in l) or ("cloudwatch" in l) for l in log)


@pytest.mark.parametrize(
    "fail, code, step",
    [("version", 3, "version"), ("dump", 3, "dump"), ("tar", 4, "archive"), ("upload", 5, "upload")],
)
def test_failures_exit_codes_and_alert(site, repo_root, fail, code, step):
    r, log = run(site, repo_root, STUB_FAIL=fail)
    assert r.returncode == code, r.stdout + r.stderr
    assert not any("cloudwatch" in line for line in log), "no success metric on failure"
    email = [line for line in log if "ses send-email" in line]
    assert len(email) == 1
    assert "--from leavo@example.test" in email[0]
    assert "--to ops@example.test second@example.test" in email[0]
    assert f"Leavo backup FAILED on" in email[0] and f"({step})" in email[0]


def test_failed_alert_email_keeps_the_exit_code(site, repo_root):
    r, _ = run(site, repo_root, STUB_FAIL="upload,email")
    assert r.returncode == 5


def test_metric_failure_still_succeeds(site, repo_root):
    r, _ = run(site, repo_root, STUB_FAIL="metric")
    assert r.returncode == 0
    assert "warning" in (r.stdout + r.stderr).lower()


def test_missing_config_key(site, repo_root):
    env_file = site / "opt-leavo" / "backup.env"
    env_file.write_text(env_file.read_text().replace("BACKUP_BUCKET=example-leavo-backups\n", ""))
    r, log = run(site, repo_root)
    assert r.returncode == 2 and "BACKUP_BUCKET" in (r.stdout + r.stderr)
    assert log == []


def test_busy_lock_exits_2(site, repo_root):
    r, log = run(site, repo_root, STUB_LOCKED=1)
    assert r.returncode == 2
    assert not any("pg_dump" in line for line in log)


@pytest.mark.parametrize("fail", ["", "version", "dump", "tar", "upload"])
def test_temp_files_removed(site, repo_root, fail):
    _, log = run(site, repo_root, STUB_FAIL=fail)
    assert any("leavo --version" in line for line in log), "the script must have run"
    assert list((site / "tmp").iterdir()) == []


@pytest.mark.parametrize("fail", ["", "upload"])
def test_no_secrets_in_output_or_arguments(site, repo_root, fail):
    r, log = run(site, repo_root, STUB_FAIL=fail)
    assert any(" s3 cp " in line for line in log), "the script must have reached the upload"
    text = r.stdout + r.stderr + "\n".join(log)
    for secret in SECRETS:
        assert secret not in text
    for line in log:
        if "amazon/aws-cli" in line:
            assert "-e AWS_ACCESS_KEY_ID " in line and "-e AWS_SECRET_ACCESS_KEY " in line


def test_scripts_are_executable(repo_root):
    for name in ("backup.sh", "verify.sh"):
        assert os.access(repo_root / "deploy" / "lightsail" / name, os.X_OK), name
