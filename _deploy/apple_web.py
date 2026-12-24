"""Install the web client on its own HTTPS listener."""

from pathlib import Path
import re
import runpy
from shutil import chown
import subprocess
from tempfile import TemporaryDirectory

from apple_web_readiness import DNS_WAIT, FRAME_OPTIONS, FRAME_POLICY, check_dns, wait_for, wait_for_https
from https_gateway import control_body_limits
from release_signature import asset_url, fetch_manifest, open_github, verify_local, verify_stream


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
{control_body_limits()}    handle {{
        reverse_proxy 127.0.0.1:27941
    }}
}}
"""


def stage_release(stage, tools, messages):
    metadata = RELEASE_METADATA.read_text(encoding="utf-8-sig")
    versions = re.findall(r"^\[([0-9]+\.[0-9]+\.[0-9]+)\][ \t]*$", metadata, re.MULTILINE)
    version = next((item for item in versions if item != "0.0.0"), None)
    if version is None:
        raise RuntimeError(messages["web_release_missing"])
    tag = f"v{version}"
    limit = tools["MAX_PACKAGE_SIZE"]
    content = stage / "content"
    try:
        manifest, _ = fetch_manifest(tag)
        asset = manifest["assets"][ASSET]
        with open_github(asset_url(tag, ASSET)) as response, (stage / ASSET).open("w+b") as package:
            verify_stream(response, asset, limit, package)
            package.seek(0)
            verify_local(package, asset, limit)
            tools["unpack"](package, content)
        if tools["read_version"](content) != int(manifest["frontend_version"]):
            raise ValueError("FRONTEND_VERSION_MISMATCH")
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as exc:
        raise RuntimeError(messages["web_checksum_failed"]) from exc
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

    release_tools = runpy.run_path(str(Path(__file__).with_name("apple_web_release.py")))
    with release_tools["lock"]():
        with TemporaryDirectory(dir=WEB_ROOT) as directory:
            stage = Path(directory)
            tag, content = stage_release(stage, release_tools, messages)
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
