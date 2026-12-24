"""Apply attested server components through a systemd-activated local socket."""

from contextlib import suppress
import fcntl
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import socket
import stat
import struct
import subprocess
import sys
from tempfile import NamedTemporaryFile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from server_update_config import is_active, plan, reload_gateways, systemctl
from server_update_packages import prepare


def replace_file(path, contents, mode):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            os.fchmod(stream.fileno(), mode)
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def write_json(path, value):
    replace_file(path, json.dumps(value).encode("utf-8"), 0o600)


def changes_for(files, work):
    changes = []
    for path, (contents, mode) in files.items():
        original = None
        if path.exists():
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_uid != 0:
                raise ValueError("INVALID_MANAGED_SERVER_FILE")
            original = path.read_bytes()
            if original == contents and stat.S_IMODE(info.st_mode) == mode:
                continue
            backup = work / f"original-{len(changes)}"
            backup.write_bytes(original)
        changes.append({"path": str(path), "backup": backup.name if original is not None else None,
                        "mode": stat.S_IMODE(info.st_mode) if original is not None else mode})
    return changes


def restore(work, journal, emit):
    emit("restoring")
    for item in reversed(journal["changes"]):
        path = Path(item["path"])
        if item["backup"] is None:
            path.unlink(missing_ok=True)
        else:
            replace_file(path, (work / item["backup"]).read_bytes(), item["mode"])
    if journal["changes"]:
        reload_gateways(journal["gateways"], journal["restart_units"])
    shutil.rmtree(work)
    emit("restored")


def verify_gateways(files, gateways, work):
    for index, (_, target, binary, _) in enumerate(gateways):
        temporary = work / f"gateway-{index}.caddy"
        temporary.write_bytes(files[Path(target)][0])
        subprocess.run([binary, "adapt", "--validate", "--config", str(temporary), "--adapter", "caddyfile"],
                       env={"PATH": "/usr/bin:/bin", "XDG_DATA_HOME": str(work / "validate-data"),
                            "XDG_CONFIG_HOME": str(work / "validate-config")},
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=True)


def stage(profile, state, request, emit):
    work = state / "pending"
    version, tag = request["version"], request["tag"]
    if not re.fullmatch(r"[0-9]{4}", version) or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("INVALID_SERVER_RELEASE")
    installed = (state / "installed").read_text(encoding="utf-8").strip()
    committed_path = state / "committed.json"
    if committed_path.exists():
        installed = max(installed, json.loads(committed_path.read_text(encoding="utf-8"))["version"])
    pending = list(state.parent.glob("*/pending"))
    if int(version) <= int(installed) or pending:
        raise ValueError("SERVER_RELEASE_NOT_NEWER_OR_PENDING")
    work.mkdir()
    try:
        prepare(Path(profile["download"]), work, Path("/opt/coincock/bin/gh"), tag, version, emit)
        write_json(work / "stage.json", {"id": request["id"], "version": version, "deadline": time.time() + 1800})
    except Exception:
        shutil.rmtree(work)
        raise


def apply(profile, state, request, emit):
    work = state / "pending"
    staged = json.loads((work / "stage.json").read_text(encoding="utf-8"))
    if staged["id"] != request["id"] or (work / "journal.json").exists():
        raise ValueError("INVALID_STAGED_SERVER_UPDATE")
    journal = None
    try:
        source = work / "server"
        files, gateways = plan(source, profile)
        verify_gateways(files, gateways, work)
        changes = changes_for(files, work)
        destinations = {item["path"] for item in changes}
        restart_units = [unit for unit, _, _, _ in gateways if f"/etc/systemd/system/{unit}" in destinations]
        touched_gateways = [gateway for gateway in gateways
                            if (gateway[1] in destinations or gateway[0] in restart_units) and is_active(gateway[0])]
        journal = {"id": request["id"], "version": staged["version"], "changes": changes, "deadline": time.time() + 1800,
                   "gateways": touched_gateways, "restart_units": restart_units}
        write_json(work / "journal.json", journal)
        emit("applying")
        for path, (contents, mode) in files.items():
            if str(path) in destinations:
                replace_file(path, contents, mode)
        if changes:
            reload_gateways(touched_gateways, restart_units)
        emit("applied")
    except Exception:
        if journal is None:
            shutil.rmtree(work)
        else:
            restore(work, journal, emit)
        raise


def handle(profile, state, request, emit):
    action = request["action"]
    if not re.fullmatch(r"[a-f0-9]{32}", request["id"]) or action not in {"stage", "apply", "commit", "rollback", "status"}:
        raise ValueError("INVALID_SERVER_UPDATE_REQUEST")
    if action == "stage":
        return stage(profile, state, request, emit)
    if action == "apply":
        return apply(profile, state, request, emit)
    work = state / "pending"
    journal_path = work / "journal.json"
    committed_path = state / "committed.json"
    committed = json.loads(committed_path.read_text(encoding="utf-8")) if committed_path.exists() else {}
    if action == "status":
        return committed.get("id") == request["id"]
    if not journal_path.exists():
        if action == "commit" and committed.get("id") != request["id"]:
            raise ValueError("MISSING_APPLIED_SERVER_UPDATE")
        if action == "rollback" and work.exists():
            stage_path = work / "stage.json"
            if stage_path.exists() and json.loads(stage_path.read_text(encoding="utf-8"))["id"] == request["id"]:
                shutil.rmtree(work)
        return
    journal = json.loads(journal_path.read_text(encoding="utf-8"))
    if journal["id"] != request["id"]:
        raise ValueError("WRONG_SERVER_UPDATE_JOB")
    if action == "rollback":
        if committed.get("id") == request["id"]:
            raise ValueError("SERVER_UPDATE_ALREADY_COMMITTED")
        restore(work, journal, emit)
    else:
        write_json(committed_path, {"id": journal["id"], "version": journal["version"]})
        shutil.rmtree(work, ignore_errors=True)
        emit("committed")


def main(instance, recover=False):
    if instance not in {"main", "test", "stable"}:
        raise ValueError("INVALID_SERVER_PROFILE")
    profile_path = Path(f"/etc/coincock/updaters/{instance}.json")
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if profile["instance"] != instance:
        raise ValueError("WRONG_SERVER_PROFILE")
    catalog = Path(profile["deploy"]) / "i18n" / f"{profile['language']}.json"
    messages = json.loads(catalog.read_text(encoding="utf-8"))["system_update"]
    state = Path(f"/var/lib/coincock-updater/{instance}")
    if recover:
        with open("/run/coincock-updater/transaction.lock", "a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            work = state / "pending"
            journal_path = work / "journal.json"
            if not journal_path.exists():
                if work.exists():
                    stage_path = work / "stage.json"
                    if not stage_path.exists() or time.time() >= json.loads(stage_path.read_text(encoding="utf-8"))["deadline"]:
                        shutil.rmtree(work)
                return
            journal = json.loads(journal_path.read_text(encoding="utf-8"))
            committed_path = state / "committed.json"
            if committed_path.exists() and json.loads(committed_path.read_text(encoding="utf-8"))["id"] == journal["id"]:
                shutil.rmtree(work)
                return
            if time.time() >= journal["deadline"]:
                restore(work, journal, lambda event: print(messages[event], flush=True))
                systemctl("--no-block", "restart", profile["backend_unit"])
        return
    allowed_user = pwd.getpwnam(profile["account"]).pw_uid
    with socket.socket(fileno=3) as listener:
        channel, _ = listener.accept()
        with channel, channel.makefile("rb") as reader:
            channel.settimeout(12)
            _, uid, _ = struct.unpack("3i", channel.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            if uid not in {0, allowed_user}:
                return

            def send(payload):
                with suppress(OSError):
                    channel.sendall(json.dumps(payload).encode("utf-8") + b"\n")

            def emit(event):
                print(messages[event], flush=True)
                send({"event": event})

            try:
                request = json.loads(reader.readline(4096))
                with open("/run/coincock-updater/transaction.lock", "a+b") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    result = handle(profile, state, request, emit)
            except Exception as error:
                print(f"{messages['failed']} ({type(error).__name__})", flush=True)
                send({"ok": False})
            else:
                send({"ok": True, "result": result})


if __name__ == "__main__":
    main(sys.argv[1], recover=sys.argv[2:] == ["--recover"])
