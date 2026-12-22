"""Install the web client on its own HTTPS listener."""

import hashlib
from pathlib import Path
import re
import runpy
from shutil import chown
import subprocess
from tempfile import TemporaryDirectory

from apple_web_readiness import DNS_WAIT, FRAME_OPTIONS, FRAME_POLICY, check_dns, wait_for, wait_for_https


GATEWAY = "coincock-apple-web.service"
GATEWAY_UNIT = Path("/etc/systemd/system") / GATEWAY
WEB_PORT = 62443
SITE = Path("/etc/coincock/caddy/AppleWeb.Caddyfile")
WEB_ROOT = Path("/var/lib/coincock/apple-web-content")
RELEASE_METADATA = Path("/var/lib/coincock/backend/version_release")
ASSET = "coincock-frontend-apple-web.tar.gz"
DOMAIN_PATTERN = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?")


def site_config(domain):
    return f"""{{
    admin unix//run/coincock-apple-web/admin.sock
    auto_https disable_redirects
    skip_install_trust
    servers {{
        protocols h1 h2
    }}
}}

http://{domain} {{
    respond 404
}}

https://{domain}:{WEB_PORT} {{
    tls {{
        issuer acme {{
            dir https://acme-v02.api.letsencrypt.org/directory
            disable_tlsalpn_challenge
        }}
    }}
    @entry path / /app
    redir @entry /app/
    handle_path /app/* {{
        root * {WEB_ROOT}/current
        header {{
            Cache-Control "no-cache"
            Content-Security-Policy "{FRAME_POLICY}"
            X-Frame-Options "{FRAME_OPTIONS}"
        }}
        file_server
    }}
    @webhooks path /webhooks /webhooks/*
    handle @webhooks {{
        respond 404
    }}
    handle {{
        reverse_proxy 127.0.0.1:27941
    }}
}}
"""


def stage_release(stage, unpack, messages):
    metadata = RELEASE_METADATA.read_text(encoding="utf-8-sig")
    versions = re.findall(r"^\[([0-9]+\.[0-9]+\.[0-9]+)\][ \t]*$", metadata, re.MULTILINE)
    version = next((item for item in versions if item != "0.0.0"), None)
    if version is None:
        raise RuntimeError(messages["web_release_missing"])
    tag = f"v{version}"
    base = f"https://github.com/Coin-Cock/coincock/releases/download/{tag}"
    for filename in (ASSET, "SHA256SUMS.txt"):
        subprocess.run([
            "curl", "--proto", "=https", "--proto-redir", "=https", "-fsSL",
            "--max-time", "120", "--max-filesize", str(256 * 1024 * 1024),
            "-o", str(stage / filename), f"{base}/{filename}",
        ], check=True)
    sums = (stage / "SHA256SUMS.txt").read_text(encoding="utf-8")
    expected = re.search(rf"^([a-f0-9]{{64}}) [ *]{re.escape(ASSET)}$", sums, re.MULTILINE)
    with (stage / ASSET).open("rb") as stream:
        if not expected or hashlib.file_digest(stream, "sha256").hexdigest() != expected[1]:
            raise RuntimeError(messages["web_checksum_failed"])
    content = stage / "content"
    unpack(stage / ASSET, content)
    return tag, content


def switch_current(target, stage):
    current = WEB_ROOT / "current"
    if target is None:
        current.unlink(missing_ok=True)
    else:
        link = stage / "current"
        link.symlink_to(target)
        link.replace(current)


def activate(domain, stage, release):
    current = WEB_ROOT / "current"
    previous_target = current.readlink() if current.is_symlink() else None
    previous_config = SITE.read_text(encoding="utf-8") if SITE.exists() else None
    updated_config = site_config(domain)
    active = subprocess.run(["systemctl", "is-active", "--quiet", GATEWAY]).returncode == 0
    switch_current(release.name, stage)
    if active and updated_config == previous_config:
        return
    temporary_site = SITE.with_suffix(".new")
    try:
        temporary_site.write_text(updated_config, encoding="utf-8")
        temporary_site.chmod(0o644)
        temporary_site.replace(SITE)
        command = ["reload"] if active else ["enable", "--now"]
        subprocess.run(["systemctl", *command, GATEWAY], check=True)
    except (OSError, subprocess.SubprocessError):
        switch_current(previous_target, stage)
        restore_config(previous_config, temporary_site)
        if not active:
            subprocess.run(["systemctl", "disable", "--now", GATEWAY], check=True)
        raise


def restore_config(previous, temporary_site):
    if previous is None:
        SITE.unlink(missing_ok=True)
    else:
        temporary_site.write_text(previous, encoding="utf-8")
        temporary_site.chmod(0o644)
        temporary_site.replace(SITE)
    temporary_site.unlink(missing_ok=True)


def setup(domain, public_ip, messages):
    if domain is None:
        try:
            domain = input(messages["web_domain_prompt"])
        except EOFError as exc:
            raise ValueError(messages["web_domain_invalid"]) from exc
    domain = domain.strip().lower()
    if not DOMAIN_PATTERN.fullmatch(domain):
        raise ValueError(messages["web_domain_invalid"])
    wait_for(
        lambda: check_dns(domain, WEB_PORT, public_ip, messages),
        "web_check_dns", DNS_WAIT, messages,
    )

    release_tools = runpy.run_path("/opt/coincock/backend/main_app/apple_web_release.py")
    with release_tools["lock"]():
        with TemporaryDirectory(dir=WEB_ROOT) as directory:
            stage = Path(directory)
            tag, content = stage_release(stage, release_tools["unpack"], messages)
            previous = release_tools["active_tag"]()
            release = WEB_ROOT / tag
            if not release.exists():
                for path in [content, *content.rglob("*")]:
                    chown(path, user="coincock-app", group="coincock-app")
                content.rename(release)
            new_gateway = not GATEWAY_UNIT.exists()
            try:
                if new_gateway:
                    unit = Path(__file__).with_name(GATEWAY).read_text(encoding="utf-8")
                    GATEWAY_UNIT.write_text(unit, encoding="utf-8")
                    GATEWAY_UNIT.chmod(0o644)
                    subprocess.run(["systemctl", "daemon-reload"], check=True)
                activate(domain, stage, release)
            except (OSError, subprocess.SubprocessError):
                if new_gateway:
                    GATEWAY_UNIT.unlink(missing_ok=True)
                    subprocess.run(["systemctl", "daemon-reload"], check=True)
                raise
            wait_for_https(domain, WEB_PORT, public_ip, GATEWAY, (release / "index.html").read_bytes(), messages)
            release_tools["prune_releases"](previous)
    print(messages["web_ready"].format(url=f"https://{domain}:{WEB_PORT}/app/"))
