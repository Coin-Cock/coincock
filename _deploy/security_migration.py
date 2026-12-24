"""Migrate an official single-instance VPS from releases 0.1.0–0.1.3."""

from contextlib import suppress
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import platform
from pwd import getpwnam
import re
import shutil
import signal
import stat
import subprocess
import sys
import tarfile
from tempfile import TemporaryDirectory
from tempfile import NamedTemporaryFile, mkdtemp
from zipfile import ZipFile

from release_signature import MANIFEST, SIGNATURE, LIMITS, asset_url, open_github, read_bounded
from release_signature import parse_manifest, verify_minisign, verify_stream

TAG = "v0.1.4"
ASSET = "coincock-server-migration-v0.1.4.pyz"
APP = Path("/opt/coincock")
STATE = Path("/var/lib/coincock/backend")
CONFIG = Path("/etc/coincock")
UNITS = Path("/etc/systemd/system")
UPDATER = Path("/var/lib/coincock-updater/main")
WEB = STATE.parent / "apple-web-content"
BACKEND = "coincock.service"
PROXY = "coincock-proxy.service"
WEBHOOK = "coincock-webhook.service"
APPLE = "coincock-apple-web.service"
SOCKET = "coincock-updater@" + "main.socket"
TIMER = "coincock-updater-recover@" + "main.timer"
INSTALLED_VERSION = "version_backend (Only For Release)"
PACKAGES = {
    "coincock-backend-ubuntu.tar.gz": 256 << 20,
    "coincock-server-ubuntu.tar.gz": 8 << 20,
    "coincock-version-release.txt": 2 << 20,
}
GH_DIGESTS = {
    "x86_64": ("amd64", "ca6e7641214fbd0e21429cec4b64a7ba626fd946d8f9d6d191467545b092015e"),
    "aarch64": ("arm64", "b1a0c0a0fcf18524e36996caddc92a062355ed014defc836203fe20fba75a38e"),
}


def run(*args, **kwargs):
    subprocess.run(args, check=True, timeout=kwargs.pop("timeout", 120), **kwargs)


def active(unit):
    return subprocess.run(["systemctl", "is-active", "--quiet", unit], timeout=10).returncode == 0


def preflight():
    if os.geteuid() != 0:
        raise ValueError("Run this migration as root. / 请使用 root 身份运行。")
    distro = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines()
                  if "=" in line)
    if distro.get("ID") != "ubuntu" or not Path("/run/systemd/system").is_dir():
        raise ValueError("An official CoinCock installation on Ubuntu is required. / 仅支持 Ubuntu 官方一键安装。")
    if any(existing(path) for path in (APP / "updater", UPDATER, CONFIG / "updaters",
                                       UNITS / "coincock-updater@.socket", UNITS / (SOCKET + ".d"))):
        raise ValueError("A server updater already exists. / 已安装服务器更新器。")
    paths = (STATE.parent / "installation", CONFIG / "installation.toml", UNITS / BACKEND, UNITS / PROXY,
             STATE / "version_release", APP / "bin/uv", APP / "bin/caddy", APP / "venv/bin/python",
             STATE.parent / "coincock-ca.crt", STATE.parent / "proxy/caddy/pki/authorities/local/root.crt")
    if (not all(path.is_file() for path in paths) or (APP / "backend/data").resolve() != STATE / "data"
            or any(path.is_symlink() or path.stat().st_uid != 0 for path in (APP, APP / "backend", APP / "venv", CONFIG))):
        raise ValueError("This is not a supported official single-instance layout. / 当前目录不是受支持的官方单实例布局。")
    if not (STATE / "data").is_dir() or (STATE / "data").is_symlink():
        raise ValueError("Invalid CoinCock data directory. / 交易数据目录异常。")
    for unit in (BACKEND, PROXY, WEBHOOK, APPLE):
        custom = UNITS / (unit + ".d")
        if custom.exists():
            raise ValueError(f"Custom service settings require manual migration. / 自定义服务配置需人工迁移。 {unit}")
    catalog = (CONFIG / "installation.toml").read_text(encoding="utf-8")
    address = ipaddress.ip_address(re.search(r'^address\s*=\s*"([^"]+)"$', catalog, re.M)[1])
    language = re.search(r'^language\s*=\s*"(en|zh)"$', catalog, re.M)[1]
    if not address.is_global:
        raise ValueError("The installed public address is invalid. / 已安装的公网地址无效。")
    metadata = (STATE / "version_release").read_text(encoding="utf-8-sig")
    version = re.search(r"^\[([0-9]+\.[0-9]+\.[0-9]+)\]", metadata, re.M)[1]
    if version not in {"0.1.0", "0.1.1", "0.1.2", "0.1.3"}:
        raise ValueError("This migration only supports v0.1.0 through v0.1.3. / 仅支持 v0.1.0 至 v0.1.3。")
    return address, language


def download(work, original, public_key):
    proofs = {}
    for name, limit in LIMITS.items():
        with open_github(asset_url(TAG, name)) as response:
            proofs[name] = read_bounded(response, limit)
    verify_minisign(proofs[MANIFEST], proofs[SIGNATURE], public_key)
    manifest = parse_manifest(proofs[MANIFEST], TAG)
    with original.open("rb") as stream:
        verify_stream(stream, manifest["assets"][ASSET], 256 << 10)
    for name, limit in PACKAGES.items():
        with open_github(asset_url(TAG, name)) as response, (work / name).open("xb") as output:
            verify_stream(response, manifest["assets"][name], limit, output)
    return manifest


def unpack(path, target, *, limit):
    target.mkdir()
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        if (sum(item.size for item in members) > limit or len(members) > 15000
                or any(not (item.isdir() or item.isfile()) or item.name.startswith("/")
                       or ".." in Path(item.name).parts for item in members)):
            raise ValueError("Unsafe release archive. / 发布包内容异常。")
        for item in members:
            name = target / item.name
            if item.isdir():
                name.mkdir(parents=True, exist_ok=True)
            else:
                name.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(item) as source, name.open("xb") as destination:
                    shutil.copyfileobj(source, destination)


def updater_cli():
    arch, checksum = GH_DIGESTS[platform.machine()]
    archive_name = f"gh_2.83.2_linux_{arch}"
    with open_github(f"https://github.com/cli/cli/releases/download/v2.83.2/{archive_name}.tar.gz") as response:
        content = read_bounded(response, 32 << 20)
    from hashlib import sha256
    from io import BytesIO
    if sha256(content).hexdigest() != checksum:
        raise ValueError("GitHub CLI verification failed. / GitHub CLI 校验失败。")
    with tarfile.open(fileobj=BytesIO(content), mode="r:gz") as archive:
        binary = archive.extractfile(f"{archive_name}/bin/gh").read()
    return binary


def profile(address, language):
    return {
        "instance": "main", "account": "coincock-app", "address": str(address), "language": language,
        "download": str(STATE / "update/download"), "deploy": str(APP / "deploy"),
        "control_port": 27841, "backend_port": 27941, "backend_unit": BACKEND,
        "proxy_unit": PROXY, "control_site": str(CONFIG / "caddy/Caddyfile"),
        "caddy": str(APP / "bin/caddy"), "control_admin": "unix//run/coincock-caddy/admin.sock",
        "proxy_admin": "unix//run/coincock-caddy/admin.sock", "webhook_ports": [27941],
        "webhook_site": str(CONFIG / "caddy/Webhook.Caddyfile"), "webhook_unit": WEBHOOK,
        "webhook_admin": "unix//run/coincock-webhook/admin.sock", "webhook_caddy": str(APP / "bin/caddy"),
    }


def configuration(work, address, language):
    import runpy
    source = work / "deploy"
    sys.path.insert(0, str(source))
    try:
        import server_update_config
        values = profile(address, language)
        files, gateways = server_update_config.plan(source, {**values, "webhook_site": None})
    finally:
        sys.path.pop(0)
    authority = f"[{address}]" if address.version == 6 else str(address)
    origin = f"https://{authority}"
    if (UNITS / WEBHOOK).is_file():
        site = Path(values["webhook_site"])
        if not site.is_file():
            raise ValueError("Existing Webhook configuration is incomplete. / Webhook 配置不完整。")
        builder = runpy.run_path(str(source / "webhook_caddy.py"))
        rules = runpy.run_path(str(source / "webhook_constants.py"))
        content = builder["build_config"](origin, rules, admin=values["webhook_admin"])
        files[site] = (content.encode("utf-8"), 0o644)
        files[UNITS / WEBHOOK] = ((source / WEBHOOK).read_bytes(), 0o644)
        gateways.append((WEBHOOK, site, values["webhook_caddy"], values["webhook_admin"]))
    files[CONFIG / "webhook-endpoint"] = (f"COINCOCK_WEBHOOK_ORIGIN={origin}\n".encode(), 0o644)
    files[CONFIG / "authorization-endpoint"] = (
        (f"COINCOCK_AUTH_ORIGIN={origin}:27841\n"
         "COINCOCK_AUTH_CA_FILE=/var/lib/coincock/coincock-ca.crt\n"
         "COINCOCK_AUTH_WEB_SITE=/etc/coincock/caddy/AppleWeb.Caddyfile\n").encode(), 0o644)
    files[CONFIG / "updaters/main.json"] = (json.dumps(values).encode(), 0o644)
    files[UNITS / (SOCKET + ".d/10-account.conf")] = (b"[Socket]\nSocketGroup=coincock-app\n", 0o644)
    files[APP / "bin/gh"] = (updater_cli(), 0o755)
    for index, (_, site, binary, _) in enumerate(gateways):
        validation = work / f"caddy-{index}"
        validation.write_bytes(files[Path(site)][0])
        env = {**os.environ, "XDG_DATA_HOME": str(work / "caddy-data"), "XDG_CONFIG_HOME": str(work / "caddy-config")}
        run(binary, "adapt", "--validate", "--config", str(validation), "--adapter", "caddyfile", env=env)
    return files, gateways


def existing(path):
    return path.exists() or path.is_symlink()


def write_file(path, content, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            os.fchmod(stream.fileno(), mode)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class Transaction:
    def __init__(self, backup):
        self.backup = backup
        self.undo = []

    def replace_file(self, destination, content, mode):
        original = None
        index = len(self.undo)
        if existing(destination):
            info = destination.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != 0:
                raise ValueError(f"Unsafe configuration file. / 配置文件不安全。 {destination}")
            original = self.backup / f"file-{index}"
            shutil.copy2(destination, original)
        self.undo.append(("file", destination, original, None))
        self.record()
        write_file(destination, content, mode)

    def swap(self, destination, replacement, backup):
        previous = backup / ("original-" + destination.name) if existing(destination) else None
        self.undo.append(("swap", destination, previous, replacement))
        self.record()
        if previous is not None:
            destination.rename(previous)
        replacement.rename(destination)

    def record(self):
        changes = [[kind, str(target), str(previous) if previous else None, str(staged) if staged else None]
                   for kind, target, previous, staged in self.undo]
        write_file(self.backup / "changes.json", json.dumps(changes).encode(), 0o600)

    def restore(self):
        failures = []
        for kind, destination, previous, replacement in reversed(self.undo):
            try:
                if kind == "swap":
                    if previous is not None and not existing(previous):
                        continue
                    if previous is None and existing(replacement):
                        continue
                    if existing(destination):
                        if existing(replacement):
                            raise OSError(f"Both staged and active paths exist: {destination}")
                        destination.rename(replacement)
                    if previous is not None:
                        previous.rename(destination)
                elif previous is not None:
                    write_file(destination, previous.read_bytes(), stat.S_IMODE(previous.stat().st_mode))
                else:
                    destination.unlink(missing_ok=True)
            except OSError as exc:
                failures.append(str(exc))
        if failures:
            raise OSError("\n".join(failures))


def verify_metadata(work, manifest):
    version = manifest["backend_version"]
    metadata = (work / "coincock-version-release.txt").read_text(encoding="utf-8-sig")
    expected = f"[{TAG[1:]}]"
    lines = metadata.splitlines()
    if (not lines or lines[0].strip() != expected or f"Backend version : {version}" not in map(str.strip, lines)
            or (work / "backend" / INSTALLED_VERSION).read_text(encoding="utf-8").strip() != version
            or int(version) <= 4):
        raise ValueError("The release versions do not match. / 发布版本信息不一致。")
    return version


def app_directory(path, mode=0o700):
    owner = getpwnam("coincock-app")
    path.mkdir(mode=mode)
    path.chmod(mode)
    os.chown(path, owner.pw_uid, owner.pw_gid)


def prepare(work, original, public_key, address, language):
    print("Verifying and preparing release v0.1.4. / 正在验证并准备 v0.1.4。", flush=True)
    manifest = download(work, original, public_key)
    unpack(work / "coincock-backend-ubuntu.tar.gz", work / "backend", limit=512 << 20)
    unpack(work / "coincock-server-ubuntu.tar.gz", work / "deploy", limit=32 << 20)
    version = verify_metadata(work, manifest)
    files, gateways = configuration(work, address, language)
    (work / "backend/data").symlink_to(STATE / "data", target_is_directory=True)
    uv = str(APP / "bin/uv")
    env = {**os.environ, "UV_PYTHON_INSTALL_DIR": str(APP / "python"), "UV_NO_CACHE": "1"}
    python = (APP / "venv/bin/python").resolve()
    if not python.is_relative_to(APP / "python"):
        raise ValueError("Unexpected backend Python runtime. / 后端 Python 环境需人工迁移。")
    run(uv, "venv", "--relocatable", "--python", str(python), str(work / "venv"), env=env)
    run(uv, "pip", "install", "--python", str(work / "venv/bin/python"), "-r",
        str(work / "backend/requirements.txt"), env=env, timeout=900)
    return version, files, gateways


def swap_runtime(transaction, work, state_backup):
    record = STATE / "update/job.json"
    if record.is_file():
        status = json.loads(record.read_text(encoding="utf-8")).get("status")
        if status in {"downloading", "installing", "restarting", "awaiting_frontend", "rolling_back"}:
            raise ValueError("An application update is in progress. / 应用内更新尚未结束。")
    runtime = state_backup / "new"
    runtime.mkdir()
    run("cp", "-a", "--", str(STATE / "data"), str(runtime / "data"), timeout=600)
    app_directory(runtime / "update")
    owner = getpwnam("coincock-app")
    metadata = runtime / "version_release"
    write_file(metadata, (work / "coincock-version-release.txt").read_bytes(), 0o600)
    os.chown(metadata, owner.pw_uid, owner.pw_gid)
    for name in ("data", "update", "version_release"):
        transaction.swap(STATE / name, runtime / name, state_backup)
    for name in ("backend", "venv"):
        transaction.swap(APP / name, work / name, transaction.backup)


def rollback(transaction, gateways, previous):
    failures = []

    def attempt(*args):
        try:
            run(*args)
        except (OSError, subprocess.SubprocessError) as exc:
            failures.append(str(exc))

    attempt("systemctl", "stop", BACKEND)
    if active(BACKEND):
        raise RuntimeError("Cannot safely restore files while the backend is running. / 后端未停止，无法安全恢复文件。")
    if (UNITS / "coincock-updater@.socket").exists():
        attempt("systemctl", "disable", "--now", TIMER, SOCKET)
        attempt("systemctl", "stop", "coincock-updater@" + "main.service", "coincock-updater-recover@" + "main.service")
    transaction.restore()
    for directory in (UPDATER, APP / "updater", CONFIG / "updaters", UNITS / (SOCKET + ".d")):
        if directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()
    attempt("systemctl", "daemon-reload")
    for unit, *_ in gateways:
        attempt("systemctl", "restart" if previous[unit] else "stop", unit)
    if previous[BACKEND]:
        attempt("systemctl", "start", BACKEND)
    if failures:
        raise RuntimeError("Some service recovery steps failed. / 部分服务恢复失败。\n" + "\n".join(failures))


def migrate(work, version, files, gateways):
    backup = Path(mkdtemp(prefix=".coincock-migration-backup-", dir=APP))
    state_backup = Path(mkdtemp(prefix=".coincock-migration-backup-", dir=STATE.parent))
    if STATE.stat().st_dev != state_backup.stat().st_dev:
        raise ValueError("The data directory is on a separate filesystem. / 数据目录位于独立文件系统，须人工迁移。")
    transaction = Transaction(backup)
    previous = {unit: active(unit) for unit in (BACKEND, *(item[0] for item in gateways))}
    for name in files:
        if existing(name) and (not stat.S_ISREG(name.lstat().st_mode) or name.lstat().st_uid != 0):
            raise ValueError(f"Unsafe configuration file. / 配置文件不安全。 {name}")
    try:
        print("Stopping CoinCock and switching releases. / 正在停止 CoinCock 并切换版本。", flush=True)
        run("systemctl", "stop", BACKEND)
        swap_runtime(transaction, work, state_backup)
        for destination, (content, mode) in files.items():
            transaction.replace_file(destination, content, mode)
        UPDATER.mkdir(parents=True, mode=0o700)
        transaction.replace_file(UPDATER / "installed", f"{version}\n".encode(), 0o600)
        if not WEB.exists():
            app_directory(WEB, 0o755)
        run("systemd-tmpfiles", "--create", "/etc/tmpfiles.d/coincock-lifecycle.conf")
        run("systemctl", "daemon-reload")
        run("systemctl", "enable", "--now", SOCKET, TIMER)
        for unit, *_ in gateways:
            if previous[unit] or unit == PROXY:
                run("systemctl", "restart", unit)
        run("systemctl", "start", BACKEND)
        run("/usr/local/bin/coincock", "check", "--wait", timeout=130)
        for unit in (BACKEND, PROXY, SOCKET, TIMER):
            if not active(unit):
                raise RuntimeError(f"Service unavailable. / 服务未就绪。 {unit}")
    except BaseException:
        with suppress(OSError):
            print(f"Restoring the previous installation. / 正在恢复原安装。\n{backup}\n{state_backup}", flush=True)
        rollback(transaction, gateways, previous)
        raise
    print(f"Migration complete. / 迁移完成。\nBackups / 备份：\n{backup}\n{state_backup}")


def main():
    preflight()
    original = Path(sys.argv[0]).resolve()
    if len(sys.argv) != 1:
        raise ValueError("Usage: python3 -B coincock-server-migration-v0.1.4.pyz")
    if input("All tasks and exchange orders cancelled, and VPS backed up? Type MIGRATE. / 已取消任务和交易所挂单并备份 VPS？输入 MIGRATE：") != "MIGRATE":
        print("Cancelled. / 已取消。")
        return
    os.umask(0o077)
    with Path("/run/lock/coincock-security-migration.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        address, language = preflight()
        with TemporaryDirectory(prefix=".security-migration-", dir=APP) as directory:
            work = Path(directory)
            with ZipFile(original) as archive:
                key = archive.read("release-signing.pub")
            version, files, gateways = prepare(work, original, key, address, language)
            run("chmod", "-R", "a+rX", str(work / "backend"), str(work / "venv"))
            migrate(work, version, files, gateways)


if __name__ == "__main__":
    for signum in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: sys.exit("Migration interrupted. / 迁移已中断。"))
    try:
        main()
    except (EOFError, KeyError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
