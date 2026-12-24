"""Persistent update state shared with the systemd launcher."""

import json
import os
from pathlib import Path
import shutil

from main_app import apple_web_release as web
from main_app import server_update

ROOT = Path(os.environ["COINCOCK_UPDATE_ROOT"]) if "COINCOCK_UPDATE_ROOT" in os.environ else None
METADATA = Path(os.environ["COINCOCK_VERSION_RELEASE_FILE"]) if ROOT else None


def read_json(path):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def write_json(path, value):
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile(dir=path.parent, encoding="utf-8", mode="w", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, ensure_ascii=False)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def job():
    return read_json(ROOT / "job.json") if ROOT else {}


def save_job(value):
    write_json(ROOT / "job.json", value)


def update_job(**changes):
    return save_job({**job(), **changes})


def release_directory(tag):
    import re

    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("INVALID_RELEASE_TAG")
    return ROOT / "releases" / tag


def remove_release(tag):
    path = release_directory(tag)
    if path.exists():
        shutil.rmtree(path)


def write_status(status, progress, **changes):
    update_job(status=status, progress=progress, **changes)


def is_trial():
    return ROOT is not None and read_json(ROOT / "active.json").get("trial") == "started"


def restore_apple_web(current):
    previous = current.get("previous_apple_web")
    if not previous:
        return
    with web.lock():
        if web.active_tag() == current["tag"]:
            web.switch(previous)
        web.discard_release(current["tag"])
        backup = ROOT / "download" / "previous-version-release"
        if backup.exists():
            os.replace(backup, METADATA)


def restore_server(current):
    events = []
    server_update.request("rollback", current, events.append)
    if events:
        update_job(server_recovery_events=events)


def select_backend(base):
    """Select the validated release, or go back if its first startup failed."""
    if ROOT is None:
        return base, None
    pointer = ROOT / "active.json"
    active = read_json(pointer)
    current = job()
    event = None
    if current.get("status") == "rolling_back":
        restore_server(current)
        event = "frontend_rollback"
        previous = current.get("previous")
        active = {"tag": previous} if previous else {}
        write_json(pointer, active)
        remove_release(current["tag"])
        downloads = ROOT / "download"
        backup = downloads / "previous-version-release"
        if backup.exists():
            os.replace(backup, METADATA)
        if downloads.exists():
            shutil.rmtree(downloads)
        write_status("failed", 0, error="BACKEND_ROLLED_BACK")
    if active.get("trial") == "started":
        if current["tag"] == active["tag"] and server_update.request("status", current):
            write_status("finished", 100)
            write_json(pointer, {"tag": active["tag"]})
            return release_directory(active["tag"]), None
        restore_apple_web(current)
        restore_server(current)
        remove_release(active["tag"])
        previous = active["previous"]
        write_json(pointer, {"tag": previous} if previous else {})
        downloads = ROOT / "download"
        backup = downloads / "previous-version-release"
        if backup.exists():
            os.replace(backup, METADATA)
        if downloads.exists():
            shutil.rmtree(downloads)
        write_status("failed", 0, error="BACKEND_ROLLED_BACK")
        return (release_directory(previous) if previous else base), boot_context(current, "startup_rollback")
    if active.get("trial") == "ready":
        write_json(pointer, {**active, "trial": "started"})
        event = "updated"
    elif current.get("status") == "installing" and current.get("backend"):
        restore_server(current)
        event = "interrupted"
        remove_release(current["tag"])
        downloads = ROOT / "download"
        if downloads.exists():
            shutil.rmtree(downloads)
        write_status("failed", 0, error="BACKEND_ROLLED_BACK")
    elif current.get("status") == "installing" and current.get("apple_web"):
        restore_apple_web(current)
        downloads = ROOT / "download"
        if downloads.exists():
            shutil.rmtree(downloads)
        write_status("failed", 0, error="FRONTEND_INSTALL_FAILED")
    backend = release_directory(active["tag"]) if active else base
    return backend, boot_context(current, event) if event else None


def boot_context(current, event):
    return {"update_phase": event, "version": current["version"], "update_id": current["id"]}
