"""Render only the CoinCock-managed targets for a server profile."""

import ipaddress
from pathlib import Path
import re
import runpy
import subprocess
import sys


DEPLOY_FILES = (
    "cli.py", "auth_admin.py", "two_step_reset.py", "apple_web.py", "apple_web_readiness.py", "apple_web_release.py",
    "lifecycle_log.py", "serve_backend.py", "coincock", "coincock-cc.sh", "i18n/en.json", "i18n/zh.json",
    "coincock-apple-web.service", "coincock-proxy.service", "coincock-webhook.service", "coincock.service",
    "coincock-lifecycle.conf", "https_gateway.py", "webhook_caddy.py", "webhook_constants.py",
    "install_system_updater.sh",
    "release_signature.py", "release-signing.pub",
)
UPDATER_FILES = ("system_updater.py", "server_update_config.py", "server_update_packages.py", "build_server_bundle.py",
                 "release_signature.py", "release-signing.pub")


def systemctl(*args):
    subprocess.run(["/usr/bin/systemctl", *args], timeout=90, check=True, stdout=subprocess.DEVNULL)


def is_active(unit):
    return subprocess.run(["/usr/bin/systemctl", "is-active", "--quiet", unit], timeout=10).returncode == 0


def backend_dropin(profile):
    state = profile["state"]
    return f"""[Service]
Environment=COINCOCK_UPDATE_ROOT={state}/update
Environment=COINCOCK_VERSION_RELEASE_FILE={state}/version_release
Environment=COINCOCK_UPDATE_UV=/opt/coincock/bin/uv
Environment=COINCOCK_SYSTEM_UPDATE_SOCKET=/run/coincock-updater/{profile['instance']}.sock
Environment=COINCOCK_LIFECYCLE_LANGUAGE={profile['language']}
Environment=UV_NO_CACHE=1
ReadWritePaths={state}
"""


def plan(source, profile):
    address = ipaddress.ip_address(profile["address"])
    authority = f"[{address}]" if address.version == 6 else str(address)
    instance = profile["instance"]
    language = profile["language"]
    if instance not in {"main", "test", "stable"} or language not in {"en", "zh"}:
        raise ValueError("INVALID_SERVER_PROFILE")
    deploy = Path(profile["deploy"])
    unit_dir = Path("/etc/systemd/system")
    files = {}

    def copy(destination, name, mode=0o644):
        files[Path(destination)] = ((source / name).read_bytes(), mode)

    for name in DEPLOY_FILES:
        copy(deploy / name, name)
    for name in UPDATER_FILES:
        copy(Path("/opt/coincock/updater") / name, name)
    for name, suffix in (("coincock-updater", "service"), ("coincock-updater", "socket"),
                         ("coincock-updater-recover", "service"), ("coincock-updater-recover", "timer")):
        copy(unit_dir / f"{name}@.{suffix}", f"{name}.{suffix}")

    control_port = profile["control_port"]
    backend_port = profile["backend_port"]
    backend_unit = profile["backend_unit"]
    proxy_unit = profile["proxy_unit"]
    caddy = Path(profile["caddy"])
    proxy = runpy.run_path(str(source / "https_gateway.py"))["build_config"]
    files[Path(profile["control_site"])] = (proxy(
        authority, control_port, backend_port, admin=profile["control_admin"], encode=instance != "main",
    ).encode("utf-8"), 0o644)
    gateways = [(proxy_unit, profile["control_site"], str(caddy), profile["proxy_admin"])]
    if instance == "main":
        copy(unit_dir / backend_unit, "coincock.service")
        copy(unit_dir / proxy_unit, "coincock-proxy.service")
        copy("/etc/tmpfiles.d/coincock-lifecycle.conf", "coincock-lifecycle.conf")
        copy("/etc/profile.d/coincock-cc.sh", "coincock-cc.sh")
        copy("/usr/local/bin/coincock", "coincock", 0o755)
        copy(deploy / "uninstall.sh", f"uninstall-{language}.sh")
    else:
        dropin = unit_dir / f"{backend_unit}.d" / "60-system-updater.conf"
        files[dropin] = (backend_dropin(profile).encode("utf-8"), 0o644)

    if profile.get("webhook_site") and Path(profile["webhook_site"]).is_file():
        webhook = runpy.run_path(str(source / "webhook_caddy.py"))
        rules = runpy.run_path(str(source / "webhook_constants.py"))
        origin_line = Path("/etc/coincock/webhook-endpoint").read_text(encoding="utf-8").strip()
        if not origin_line.startswith("COINCOCK_WEBHOOK_ORIGIN="):
            raise ValueError("SERVER_WEBHOOK_ORIGIN_MISSING")
        origin = origin_line.removeprefix("COINCOCK_WEBHOOK_ORIGIN=")
        site = profile["webhook_site"]
        routes = None
        if "webhook_route" in profile:
            route = webhook["build_route"](backend_port, rules)
            files[Path(profile["webhook_route"])] = (route.encode("utf-8"), 0o644)
            peer_route = Path(profile["webhook_peer_route"]).read_text(encoding="utf-8")
            routes = (route, peer_route) if backend_port == 27940 else (peer_route, route)
        files[Path(site)] = (webhook["build_config"](
            origin, rules, admin=profile["webhook_admin"], routes=routes,
        ).encode("utf-8"), 0o644)
        unit = profile["webhook_unit"]
        if instance == "main":
            copy(unit_dir / unit, "coincock-webhook.service")
        gateways.append((unit, site, profile["webhook_caddy"], profile["webhook_admin"]))

    if instance == "main" and (unit_dir / "coincock-apple-web.service").is_file():
        site = Path("/etc/coincock/caddy/AppleWeb.Caddyfile")
        domain = re.search(r"^https://([a-z0-9.-]+):62443\s*\{", site.read_text(encoding="utf-8"), re.M)[1]
        sys.path.insert(0, str(source))
        try:
            web = runpy.run_path(str(source / "apple_web.py"))["site_config"]
        finally:
            sys.path.pop(0)
        files[site] = (web(domain).encode("utf-8"), 0o644)
        copy(unit_dir / "coincock-apple-web.service", "coincock-apple-web.service")
        gateways.append(("coincock-apple-web.service", str(site), str(caddy), None))
    return files, gateways


def reload_gateways(gateways, restart_units=()):
    systemctl("daemon-reload")
    for unit, site, binary, admin in gateways:
        if not is_active(unit):
            systemctl("start", unit)
        elif admin == "off" or unit in restart_units:
            systemctl("restart", unit)
        elif admin:
            subprocess.run([binary, "reload", "--address", admin, "--config", site, "--adapter", "caddyfile"],
                           timeout=45, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            systemctl("reload", unit)
