"""US2 / contracts/network-surface.md / research R9, R16: the generic Lightsail deploy kit.

The override must keep Leavo and the database private, put every service on one network whose
subnet equals LEAVO_TRUSTED_PROXIES (constitution III), and carry no company names (FR-026).
"""

import re

import pytest
import yaml

SUBNET = "172.30.0.0/24"


class ComposeLoader(yaml.SafeLoader):
    """Understands Compose's merge tags (!reset, !override)."""


def _tagged(loader, node):
    if isinstance(node, yaml.SequenceNode):
        return loader.construct_sequence(node)
    if isinstance(node, yaml.MappingNode):
        return loader.construct_mapping(node)
    return loader.construct_scalar(node)


ComposeLoader.add_constructor("!reset", _tagged)
ComposeLoader.add_constructor("!override", _tagged)


@pytest.fixture
def kit(repo_root):
    return repo_root / "deploy" / "lightsail"


@pytest.fixture
def override(kit):
    return yaml.load((kit / "docker-compose.override.yml").read_text(), Loader=ComposeLoader)


@pytest.fixture
def caddyfile(kit):
    return (kit / "Caddyfile").read_text()


def test_leavo_publishes_no_ports(kit, override):
    assert re.search(r"^  leavo:\n    ports: !reset \[\]", (kit / "docker-compose.override.yml").read_text(), re.M)
    assert override["services"]["leavo"]["ports"] == []


def test_db_publishes_no_ports(override):
    assert "ports" not in override["services"].get("db", {})


def test_only_caddy_publishes_80_and_443(override):
    published = {name: svc.get("ports") for name, svc in override["services"].items() if svc.get("ports")}
    assert published == {"caddy": ["80:80", "443:443"]}


def test_caddy_is_pinned_to_an_exact_version(override):
    image = override["services"]["caddy"]["image"]
    assert re.fullmatch(r"caddy:\d+\.\d+\.\d+", image), f"pin Caddy exactly, not {image!r}"


def test_one_shared_network_with_the_trusted_subnet(override):
    networks = override["networks"]
    assert list(networks) == ["default"], "pin Compose's default network; add no other network"
    assert networks["default"]["name"] == "leavo-net"
    assert networks["default"]["ipam"]["config"] == [{"subnet": SUBNET}]
    for name, svc in override["services"].items():
        assert "networks" not in svc, f"{name} must stay on the default network"


def test_readme_trusted_proxies_matches_the_subnet(kit):
    readme = (kit / "README.md").read_text()
    assert f"LEAVO_TRUSTED_PROXIES={SUBNET}" in readme


def test_caddy_reads_host_and_email_from_env(override):
    env = override["services"]["caddy"]["environment"]
    assert "LEAVO_HOST" in env and "ACME_EMAIL" in env


def test_caddyfile_has_no_access_log(caddyfile):
    assert not re.search(r"^\s*log\b", caddyfile, re.M), "FR-012a: no access log"


def test_caddyfile_routes(caddyfile):
    assert "{$LEAVO_HOST} {" in caddyfile
    assert "reverse_proxy leavo:8080" in caddyfile
    assert re.search(r"respond /metrics\*? 404", caddyfile)
    # Plain HTTP: the named host and the bare IP each get their own block sharing one snippet. A
    # combined `http://{$LEAVO_HOST}, http://` block loses the host name, and Caddy's automatic
    # HTTPS redirect then answers http://HOST/readyz with a 308.
    directives = re.sub(r"(?m)^\s*#.*$", "", caddyfile)
    assert not re.search(r"http://\{\$LEAVO_HOST\}\s*,", directives)
    snippet = caddyfile.split("(plain_http) {", 1)[1].split("\n}\n", 1)[0]
    assert re.search(r"handle /readyz \{\s*reverse_proxy leavo:8080", snippet)
    assert "redir https://{$LEAVO_HOST}{uri} 308" in snippet
    for site in ("http://{$LEAVO_HOST} {", "http:// {"):
        block = caddyfile.split(site, 1)[1].split("\n}\n", 1)[0]
        assert "import plain_http" in block, site
    assert "email {$ACME_EMAIL}" in caddyfile


def test_kit_has_no_company_names(kit):
    files = [p for p in kit.rglob("*") if p.is_file() and p.name != ".gitkeep"]
    assert len(files) >= 8, "kit files missing"
    for path in files:
        if path.is_file():
            text = path.read_text().lower()
            assert "aktivo" not in text, f"{path.name} names the company (FR-026)"


# --- Operator docs keep their safety steps (T071, T084, T086) --------------------------------

def doc(repo_root, name):
    return (repo_root / "docs" / "book" / "src" / "operate" / name).read_text()


@pytest.mark.parametrize(
    "phrase",
    [
        "backup.sh --label pre-upgrade",  # copy first (FR-019, R18)
        "cosign verify",                  # signature before deploying (FR-004a)
        "git ls-remote",                  # fork tag = upstream tag commit (FR-006a)
        "fix forward",                    # rollback only before the finish is announced (FR-030a)
        "outside working hours",          # maintenance window (FR-030), generic wording
        "15 minutes",                     # maximum planned interruption (FR-030)
        "verify.sh",                      # checks after every upgrade
    ],
)
def test_upgrade_doc_keeps_its_safety_steps(repo_root, phrase):
    assert phrase in doc(repo_root, "upgrade.md")


def test_upgrade_doc_is_generic(repo_root):
    text = doc(repo_root, "upgrade.md").lower()
    for word in ("aktivo", "sgt", "singapore"):
        assert word not in text


def test_secret_rotation_covers_every_credential(repo_root):
    text = doc(repo_root, "secret-rotation.md")
    for phrase in ("every 12 months", "SMTP", "backup", "DB_PASSWORD", "signs **everyone** out"):
        assert phrase in text


def test_fork_promotion_is_documented(repo_root):
    text = doc(repo_root, "fork.md")
    for phrase in ("UPSTREAM", "test_workflows.py", "LATEST_RELEASE_URL"):
        assert phrase in text
    summary = (repo_root / "docs" / "book" / "src" / "SUMMARY.md").read_text()
    assert "operate/fork.md" in summary


# A company copy can be a public fork or a private copy (a fork of a public repository can't be
# made private). A private copy has no "Sync fork" button, and its image is private, so the
# server must log in to the registry with a read-only token.


def test_own_copy_doc_covers_a_private_copy(repo_root):
    text = doc(repo_root, "fork.md")
    for phrase in ("private copy", "--private", "Package settings", "read:packages"):
        assert phrase in text, phrase


def test_upgrade_syncs_an_own_copy_with_a_fast_forward_push(repo_root):
    text = doc(repo_root, "upgrade.md")
    assert "git push company origin/main:main" in text
    assert "Sync fork" in text  # the public-fork path stays documented


def test_lightsail_install_uses_your_own_image_and_can_pull_a_private_one(repo_root):
    text = (repo_root / "docs" / "book" / "src" / "install" / "lightsail.md").read_text()
    assert "LEAVO_IMAGE=ghcr.io/<owner>/leavo:" in text
    assert "docker login ghcr.io" in text
    assert "--password-stdin" in text  # never put the token on the command line
    assert "read:packages" in text


def test_lightsail_install_keeps_swap_as_a_last_resort(repo_root):
    # research R14: 1 GB swap with vm.swappiness=10, kept across reboots
    text = (repo_root / "docs" / "book" / "src" / "install" / "lightsail.md").read_text()
    assert "fallocate -l 1G /swapfile" in text
    assert "vm.swappiness=10" in text
    assert "/etc/sysctl.d/" in text  # persists after a reboot, not just sysctl -w


def test_secret_rotation_covers_the_registry_pull_token(repo_root):
    text = doc(repo_root, "secret-rotation.md")
    assert "read:packages" in text


def test_kit_smoke_publishes_caddy_on_loopback_only(repo_root):
    """CI runners can hold 443 on another loopback address (an outbound proxy on 127.0.0.2), which
    blocks a 0.0.0.0 bind. The smoke overlay replaces Caddy's ports with 127.0.0.1 binds; the
    production override keeps 80 and 443 on every address."""
    path = repo_root / "scripts" / "ci" / "smoke.override.yml"
    assert re.search(r"^  caddy:\n    ports: !override", path.read_text(), re.M), "use !override, or Compose appends"
    smoke = yaml.load(path.read_text(), Loader=ComposeLoader)
    assert smoke["services"]["caddy"]["ports"] == ["127.0.0.1:80:80", "127.0.0.1:443:443"]
