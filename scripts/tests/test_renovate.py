"""Constitution "Additional constraints" / research R13: pinned images stay current via Renovate.

Caddy's pin lives in a compose file, which Renovate's docker-compose manager reads by default.
The aws-cli pin lives in backup.sh, so a regex manager must find its `# renovate:` comment.
"""

import json
import re

AWS_LINE = re.compile(
    r'^# renovate: datasource=docker depName=amazon/aws-cli\n'
    r'AWS_CLI_IMAGE="\$\{AWS_CLI_IMAGE:-amazon/aws-cli:(\d+\.\d+\.\d+)\}"$',
    re.M,
)


def test_backup_sh_pins_aws_cli_with_an_annotation(repo_root):
    script = (repo_root / "deploy" / "lightsail" / "backup.sh").read_text()
    assert AWS_LINE.search(script), "annotated, exact amazon/aws-cli default missing"


def regex_managers(repo_root):
    config = json.loads((repo_root / "renovate.json").read_text())
    return [m for m in config.get("customManagers", []) if m.get("customType") == "regex"]


def js_to_py(pattern):
    return pattern.replace("(?<", "(?P<")


def test_renovate_regex_manager_extracts_the_pin(repo_root):
    managers = regex_managers(repo_root)
    assert managers, "renovate.json needs a regex customManager"
    script = (repo_root / "deploy" / "lightsail" / "backup.sh").read_text()
    found = []
    for manager in managers:
        files = manager.get("managerFilePatterns", manager.get("fileMatch", []))
        if not any(re.search(p.strip("/"), "deploy/lightsail/backup.sh") for p in files):
            continue
        for pattern in manager["matchStrings"]:
            for m in re.finditer(js_to_py(pattern), script):
                found.append(m.groupdict())
    assert any(
        f.get("depName") == "amazon/aws-cli"
        and f.get("datasource") == "docker"
        and re.fullmatch(r"\d+\.\d+\.\d+", f.get("currentValue", ""))
        for f in found
    ), found


def test_override_is_seen_by_the_compose_manager():
    # Renovate's default docker-compose managerFilePatterns.
    assert re.search(r"(^|/)(?:docker-)?compose[^/]*\.ya?ml$", "deploy/lightsail/docker-compose.override.yml")
