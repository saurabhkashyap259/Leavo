"""contracts/server-env.md › systemd units, and the backup user's IAM policy (FR-020, FR-021a)."""

import configparser
import json

import pytest


@pytest.fixture
def kit(repo_root):
    return repo_root / "deploy" / "lightsail"


def unit(path):
    parser = configparser.ConfigParser(strict=False, interpolation=None)
    parser.optionxform = str
    parser.read_string(path.read_text())
    return parser


def test_timer(kit):
    timer = unit(kit / "leavo-backup.timer")
    assert timer["Timer"]["OnCalendar"] == "*-*-* 17:30:00 UTC"
    assert timer["Timer"]["Persistent"] == "true"
    assert timer["Install"]["WantedBy"] == "timers.target"


def test_service(kit):
    service = unit(kit / "leavo-backup.service")["Service"]
    assert service["Type"] == "oneshot"
    assert service["WorkingDirectory"] == "/opt/leavo"
    assert service["ExecStart"] == "/opt/leavo/backup.sh"


def policy(kit):
    return json.loads((kit / "iam-backup-policy.json").read_text())


def test_policy_allows_only_three_actions(kit):
    statements = policy(kit)["Statement"]
    actions = sorted(
        a for s in statements for a in ([s["Action"]] if isinstance(s["Action"], str) else s["Action"])
    )
    assert actions == ["cloudwatch:PutMetricData", "s3:PutObject", "ses:SendEmail"]
    assert all(s["Effect"] == "Allow" for s in statements)


def statement(kit, action):
    return next(s for s in policy(kit)["Statement"] if s["Action"] == action)


def test_put_object_only_under_the_prefix(kit):
    assert statement(kit, "s3:PutObject")["Resource"] == "arn:aws:s3:::${BUCKET}/leavo/*"


def test_send_email_only_from_the_sender(kit):
    cond = statement(kit, "ses:SendEmail")["Condition"]
    assert cond == {"StringEquals": {"ses:FromAddress": "${FROM}"}}


def test_metric_only_in_the_namespace(kit):
    cond = statement(kit, "cloudwatch:PutMetricData")["Condition"]
    assert cond == {"StringEquals": {"cloudwatch:namespace": "Leavo/Backup"}}


def test_no_read_list_or_delete(kit):
    text = (kit / "iam-backup-policy.json").read_text()
    for forbidden in ("s3:Get", "s3:List", "s3:Delete", '"s3:*"', '"*"'):
        assert forbidden not in text.replace('"Resource": "*"', "")


def test_backup_env_example_lists_keys_without_values(kit):
    lines = [l for l in (kit / "backup.env.example").read_text().splitlines() if l and not l.startswith("#")]
    keys = {l.split("=", 1)[0] for l in lines}
    assert keys == {
        "BACKUP_BUCKET", "BACKUP_PREFIX", "AWS_REGION", "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY", "ALERT_FROM", "ALERT_TO", "METRIC_NAMESPACE",
    }
    secrets = [l for l in lines if l.startswith(("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"))]
    assert all(l.endswith("=") for l in secrets), "no key values in the example"
    assert "# AWS_CLI_IMAGE=" in (kit / "backup.env.example").read_text()
