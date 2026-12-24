"""Coordinate release downloads, software activation, and version publication."""

import asyncio
from contextlib import nullcontext, suppress
from io import BytesIO
import os
from pathlib import Path
import shutil
import sys
import tarfile
from tempfile import NamedTemporaryFile
from uuid import uuid4

from exchanges.utils import dlog
from main_app import apple_web_release as web, lifecycle_audit, power, release_assets as assets, state, update_state as storage
from main_app import server_update
from main_app.log_language import get_log_language
from main_app.log_text import log_message, log_message_for
from main_app.release_signature import LIMITS, MANIFEST, SIGNATURE, read_bounded, verify_local, verify_manifest
from main_app.version_release_notes import parse_release_blocks

BACKEND = Path(__file__).resolve().parents[1]
_worker = None


def log(stage, **params):
    dlog("UPDATE", log_message(f"software_update.{stage}", **params))


def log_server(stage):
    locale = os.environ.get("COINCOCK_LIFECYCLE_LANGUAGE") or get_log_language()
    dlog("UPDATE", log_message_for(locale, f"software_update.{stage}"))


def install_stage(stage, progress, **params):
    storage.write_status("installing", progress)
    log(stage, **params)


def record_lifecycle(event, current, *, exit_code=None, **details):
    lifecycle_audit.record_event(
        event, exit_code=exit_code, version=current["version"], update_id=current["id"], **details,
    )


def info():
    current = storage.job()
    return {
        **{field: current.get(field) for field in
           ("id", "tag", "version", "status", "progress", "frontend", "backend", "apple_web", "error")},
        "backend_directory": str(storage.ROOT / "download") if current.get("backend") else None,
        "frontend_directory": str(web.ROOT) if current.get("apple_web") else None,
    }


def plan(frontend_version, mobile_platform=None, mobile_version=None, *, apple_web=False):
    release = assets.latest_release()
    metadata = storage.METADATA if storage.ROOT else BACKEND / "version_release"
    current = assets.parse_metadata(metadata.read_bytes())[0]
    local_backend = assets.read_component(assets.read_backend_version())
    target_backend = assets.read_component(release["backend_version"])
    needs_backend = local_backend < target_backend
    target_frontend = assets.read_component(release["frontend_version"])
    web_version = web.installed_version() if apple_web and storage.ROOT else None
    needs_web = web_version is not None and web_version < target_frontend
    if needs_web and web.ASSET not in release["assets"]:
        raise ValueError("RELEASE_ASSET_MISSING")
    needs_desktop = not apple_web and frontend_version is not None and assets.read_component(frontend_version) < target_frontend
    needs_frontend = needs_web or needs_desktop
    current_release = assets.version_tuple(current)
    target_release = assets.version_tuple(release["version"])
    if (target_release < current_release or target_backend < local_backend
            or (frontend_version is not None and target_frontend < assets.read_component(frontend_version))
            or (web_version is not None and target_frontend < web_version)):
        raise ValueError("UPDATE_RELEASE_DOWNGRADE")
    mobile_asset = assets.MOBILE_ASSETS.get(mobile_platform)
    mobile_update = None
    if mobile_asset in release["assets"] and mobile_version is not None:
        if assets.version_tuple(mobile_version) < target_release:
            mobile_update = {
                "platform": mobile_platform, "tag": release["tag"],
                **{key: release["assets"][mobile_asset][key] for key in ("sha256", "size")},
            }
    return release, {
        "current": current, "latest": release["version"], "tag": release["tag"],
        "backend": needs_backend, "frontend": needs_frontend, "apple_web": needs_web,
        "mobile_update": mobile_update,
        "available": current_release <= target_release and (
            current_release < target_release or needs_backend or needs_frontend
        ),
        "enabled": storage.ROOT is not None and (not needs_backend or server_update.configured()),
    }


def clear_download():
    directory = storage.ROOT / "download"
    if directory.exists():
        shutil.rmtree(directory)


def match_job(owner, job_id):
    current = storage.job()
    if current.get("id") != job_id or current.get("owner") != owner:
        raise ValueError("UPDATE_JOB_NOT_FOUND")
    return current


def preview(owner, job_id):
    job = match_job(owner, job_id)
    if job["status"] != "downloaded":
        raise ValueError("UPDATE_NOT_AVAILABLE")
    directory = storage.ROOT / "download"
    metadata = verified_metadata(directory, downloaded_manifest(directory, job))
    blocks = parse_release_blocks(metadata.decode("utf-8-sig"), include_latest_content=True)
    if not blocks or blocks[0]["version"] != job["version"]:
        raise ValueError("INVALID_RELEASE_METADATA")
    return {
        "current": assets.parse_metadata(storage.METADATA.read_bytes())[0],
        "release": blocks[0],
    }


def start_download(owner, release, plan):
    global _worker
    if not plan["enabled"] or power.power_state != "on" or not plan["available"]:
        raise ValueError("UPDATE_NOT_AVAILABLE")
    if storage.job().get("status") in {"downloading", "downloaded", "installing", "restarting", "awaiting_frontend"}:
        raise ValueError("UPDATE_ALREADY_PENDING")
    clear_download()
    storage.save_job({
        "id": uuid4().hex, "owner": owner, "tag": release["tag"], "version": release["version"],
        "frontend": plan["frontend"], "backend": plan["backend"],
        **({"apple_web": True} if plan["apple_web"] else {}),
        "status": "downloading", "progress": 0,
        "frontend_version": release["frontend_version"], "backend_version": release["backend_version"],
    })
    _worker = asyncio.create_task(download(release, plan["backend"], plan["apple_web"]))
    return info()


async def download(release, backend, apple_web):
    try:
        await asyncio.to_thread(download_assets, release, backend, apple_web)
        storage.write_status("downloaded", 100)
        log("downloaded", version=release["version"])
    except Exception as exc:
        clear_download()
        storage.write_status("failed", 0, error="UPDATE_DOWNLOAD_FAILED")
        log("failed", reason=type(exc).__name__)


def download_assets(release, backend, apple_web):
    directory = storage.ROOT / "download"
    directory.mkdir()
    (directory / assets.METADATA_ASSET).write_bytes(release["metadata"])
    for name, content in release["proofs"].items():
        (directory / name).write_bytes(content)
    if backend:
        with (directory / assets.BACKEND_ASSET).open("wb") as output:
            assets.verified_asset(release["assets"][assets.BACKEND_ASSET], output, assets.BACKEND_LIMIT)
        for name, limit in assets.SERVER_ASSETS.items():
            with (directory / name).open("wb") as output:
                assets.verified_asset(release["assets"][name], output, limit)
    if apple_web:
        package = directory / web.ASSET
        with package.open("wb") as output:
            assets.verified_asset(release["assets"][web.ASSET], output, web.MAX_PACKAGE_SIZE)


def downloaded_manifest(directory, current):
    proofs = {}
    for name, limit in LIMITS.items():
        with (directory / name).open("rb") as stream:
            proofs[name] = read_bounded(stream, limit)
    manifest = verify_manifest(proofs[MANIFEST], proofs[SIGNATURE], current["tag"])
    if any(manifest[key] != current[key] for key in ("frontend_version", "backend_version")):
        raise ValueError("RELEASE_TAG_MISMATCH")
    return manifest["assets"]


def verified_metadata(directory, trusted):
    with (directory / assets.METADATA_ASSET).open("rb") as stream:
        metadata = read_bounded(stream, assets.METADATA_LIMIT)
    verify_local(BytesIO(metadata), trusted[assets.METADATA_ASSET], assets.METADATA_LIMIT)
    return metadata


def discard(owner, job_id):
    current = match_job(owner, job_id)
    if current["status"] not in {"downloaded", "failed"}:
        raise ValueError("UPDATE_BUSY")
    clear_download()
    storage.save_job({})


def publish_metadata(metadata):
    with NamedTemporaryFile(dir=storage.METADATA.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(metadata)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, storage.METADATA)
    finally:
        temporary.unlink(missing_ok=True)


def finish_if_ready(*, cleanup_previous=True):
    current = storage.job()
    if not current.get("backend_done") or not current.get("frontend_done"):
        storage.write_status("awaiting_frontend", 95)
        log("awaiting_frontend")
        return
    directory = storage.ROOT / "download"
    trusted = downloaded_manifest(directory, current)
    metadata = verified_metadata(directory, trusted)
    with web.lock() if current.get("apple_web") else nullcontext():
        if current.get("apple_web"):
            content = directory / "apple-web"
            with (directory / web.ASSET).open("rb") as stream:
                verify_local(stream, trusted[web.ASSET], web.MAX_PACKAGE_SIZE)
                web.unpack(stream, content)
            if web.read_version(content) != assets.read_component(current["frontend_version"]):
                raise ValueError("FRONTEND_VERSION_MISMATCH")
            previous = web.active_tag()
            if previous is None:
                raise ValueError("FRONTEND_INSTALL_FAILED")
            backup = directory / "previous-version-release"
            if not backup.exists():
                shutil.copyfile(storage.METADATA, backup)
            storage.update_job(previous_apple_web=previous)
            web.publish(current["tag"], content)
        publish_metadata(metadata)
        if current["backend"]:
            server_update.request("commit", current, log_server)
            storage.write_json(storage.ROOT / "active.json", {"tag": current["tag"]})
        storage.write_status("finished", 100)
        if current.get("apple_web"):
            web.prune_releases(previous)
    clear_download()
    previous = current.get("previous")
    if previous and cleanup_previous:
        storage.remove_release(previous)
    log("finished", version=current["version"])


def report_frontend(owner, job_id, version, installed, request_shutdown):
    current = match_job(owner, job_id)
    if (not current["frontend"] or current.get("apple_web")
            or current["status"] not in {"installing", "restarting", "awaiting_frontend"}):
        raise ValueError("UPDATE_NOT_INSTALLING")
    if current.get("frontend_done") or current.get("frontend_failed"):
        return
    if not installed or version != current["frontend_version"]:
        storage.update_job(frontend_failed=True)
        if current.get("backend_done"):
            if current["backend"]:
                schedule_rollback(current, request_shutdown)
            else:
                clear_download()
                storage.write_status("failed", 0, error="FRONTEND_INSTALL_FAILED")
        log("failed", reason="FRONTEND_INSTALL_FAILED")
        return
    storage.update_job(frontend_done=True)
    log("frontend_installed", version=current["version"])
    if current.get("backend_done"):
        try:
            finish_if_ready()
        except (OSError, RuntimeError, ValueError) as exc:
            log("failed", reason=type(exc).__name__)
            if current["backend"]:
                schedule_rollback(current, request_shutdown)
            else:
                storage.write_status("failed", 0, error="FRONTEND_INSTALL_FAILED")


def start_install(owner, job_id, request_shutdown):
    global _worker
    from main_app import lifecycle

    current = match_job(owner, job_id)
    if (current["status"] != "downloaded" or power.power_state != "on"
            or state.get_system_shutdown_flag() or lifecycle.is_standard_restart_running()):
        raise ValueError("UPDATE_BUSY")
    if current["backend"] and (request_shutdown is None or not server_update.configured()):
        raise ValueError("UPDATE_SERVICE_REQUIRED")
    storage.write_status(
        "installing", 5, frontend_done=not current["frontend"] or bool(current.get("apple_web")),
        backend_done=not current["backend"],
    )
    if current["backend"]:
        power.power_state = "updating"
        _worker = asyncio.create_task(install_backend(current, request_shutdown))
    elif current.get("apple_web"):
        _worker = asyncio.create_task(install_apple_web())
    else:
        finish_if_ready()
    return info()


async def install_apple_web():
    try:
        await asyncio.to_thread(finish_if_ready)
    except Exception as exc:
        if storage.job()["status"] != "finished":
            storage.restore_apple_web(storage.job())
            clear_download()
            storage.write_status("failed", 0, error="FRONTEND_INSTALL_FAILED")
        log("failed", reason=type(exc).__name__)


def unpack_backend(target, current):
    directory = storage.ROOT / "download"
    trusted = downloaded_manifest(directory, current)[assets.BACKEND_ASSET]
    target.mkdir(parents=True)
    with (directory / assets.BACKEND_ASSET).open("rb") as stream:
        verify_local(stream, trusted, assets.BACKEND_LIMIT)
        extract_backend(stream, target)
    if (target / assets.BACKEND_VERSION).read_text(encoding="utf-8").strip() != current["backend_version"]:
        raise ValueError("BACKEND_VERSION_MISMATCH")
    (target / "data").symlink_to(storage.ROOT.parent / "data", target_is_directory=True)


def extract_backend(stream, target):
    with tarfile.open(fileobj=stream, mode="r:gz") as archive:
        members = archive.getmembers()
        if sum(member.size for member in members) > 512 * 1024 * 1024:
            raise ValueError("RELEASE_ARCHIVE_TOO_LARGE")
        for member in members:
            parts = Path(member.name).parts
            if (not (member.isfile() or member.isdir()) or ".." in parts
                    or (parts and parts[0] in {"data", "version", "version_release"})):
                raise ValueError("INVALID_RELEASE_ARCHIVE")
        archive.extractall(target, members=members, filter="data")


async def install_backend(current, request_shutdown):
    target = storage.release_directory(current["tag"])
    quiesced = False
    try:
        await asyncio.to_thread(server_update.request, "stage", current, log_server)
        record_lifecycle("update_combined_stop_requested" if current["frontend"] else "update_stop_requested", current)
        log("stopping")
        quiesced = await power.quiesce_for_update(report=install_stage)
        if not quiesced:
            raise RuntimeError("UPDATE_SHUTDOWN_FAILED")
        record_lifecycle("update_business_stopped", current)
        install_stage("unpacking", 45, version=current["version"])
        await asyncio.to_thread(unpack_backend, target, current)
        environment = target / ".venv"
        install_stage("creating_environment", 55)
        await run_install_command(target, sys.executable, "-m", "venv", "--without-pip", str(environment))
        install_stage("installing_dependencies", 65)
        await run_install_command(
            target, os.environ["COINCOCK_UPDATE_UV"], "pip", "install", "--python",
            str(environment / "bin/python"), "-r", str(target / "requirements.txt"), report_wait=True,
        )
        install_stage("preparing_activation", 82)
        await asyncio.to_thread(server_update.request, "apply", current, log_server)
        active = storage.ROOT / "active.json"
        previous = storage.read_json(active).get("tag")
        shutil.copyfile(storage.METADATA, storage.ROOT / "download/previous-version-release")
        storage.write_status("restarting", 90, previous=previous)
        storage.write_json(active, {"tag": current["tag"], "previous": previous, "trial": "ready"})
        log("restarting")
        request_shutdown(lambda: record_lifecycle("update_exit", current, exit_code=0))
    except Exception as exc:
        try:
            await asyncio.to_thread(server_update.request, "rollback", current, log_server)
        except (OSError, ValueError, RuntimeError):
            log_server("server_recovery_pending")
        active = storage.ROOT / "active.json"
        selected = storage.read_json(active)
        if selected.get("trial") == "ready" and selected["tag"] == current["tag"]:
            previous = selected["previous"]
            storage.write_json(active, {"tag": previous} if previous else {})
        storage.remove_release(current["tag"])
        clear_download()
        storage.write_status("failed", 0, error="BACKEND_INSTALL_FAILED")
        log("failed", reason=type(exc).__name__)
        record_lifecycle("update_install_failed", current, reason=type(exc).__name__)
        if quiesced:
            await power.run_power_on()
            record_lifecycle(
                "update_business_resumed" if power.power_state == "on" else "update_recovery_failed", current,
            )
        log("rolled_back")


async def run_install_command(target, *command, report_wait=False):
    process = await asyncio.create_subprocess_exec(*command, cwd=target)
    waiter = asyncio.create_task(process.wait())
    interval = 15 if report_wait else 600
    try:
        for elapsed in range(interval, 601, interval):
            done, _ = await asyncio.wait({waiter}, timeout=interval)
            if done:
                if waiter.result():
                    raise RuntimeError("UPDATE_DEPENDENCY_INSTALL_FAILED")
                return
            if elapsed < 600:
                log("dependencies_running", seconds=elapsed)
        raise RuntimeError("UPDATE_DEPENDENCY_INSTALL_TIMEOUT")
    finally:
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
        await waiter


def schedule_rollback(current, request_shutdown):
    global _worker
    power.power_state = "updating"
    storage.write_status("rolling_back", 97)
    _worker = asyncio.create_task(rollback_backend(current, request_shutdown))


async def rollback_backend(current, request_shutdown):
    record_lifecycle("update_rollback_stop_requested", current)
    log("stopping")
    if not await power.quiesce_for_update():
        storage.write_status("failed", 0, error="BACKEND_ROLLBACK_FAILED")
        log("failed", reason="BACKEND_ROLLBACK_FAILED")
        record_lifecycle("update_rollback_stop_failed", current)
        return
    record_lifecycle("update_rollback_business_stopped", current)
    previous = current.get("previous")
    storage.write_json(storage.ROOT / "active.json", {"tag": previous} if previous else {})
    request_shutdown(lambda: record_lifecycle("update_rollback_exit", current, exit_code=0))


def after_startup(request_shutdown):
    if storage.ROOT is None:
        return
    current = storage.job()
    for event in current.get("server_recovery_events", ()):
        log_server(event)
    if current.get("server_recovery_events"):
        storage.update_job(server_recovery_events=[])
    if current.get("status") == "downloading":
        clear_download()
        storage.write_status("failed", 0, error="UPDATE_DOWNLOAD_INTERRUPTED")
        log("failed", reason="UPDATE_DOWNLOAD_INTERRUPTED")
    if current.get("error") == "BACKEND_ROLLED_BACK":
        log("rolled_back")
    active = storage.ROOT / "active.json"
    selected = storage.read_json(active)
    if selected.get("trial") != "started":
        return
    log("server_ready", version=current["version"])
    storage.update_job(backend_done=True)
    if current.get("frontend_failed"):
        storage.write_json(active, {"tag": selected["tag"]})
        schedule_rollback(current, request_shutdown)
        return
    try:
        finish_if_ready(cleanup_previous=False)
    except (KeyError, OSError, RuntimeError, ValueError) as exc:
        log("failed", reason=type(exc).__name__)
        storage.write_json(active, {"tag": selected["tag"]})
        schedule_rollback(current, request_shutdown)
        return
    if storage.job()["status"] == "finished":
        if selected.get("previous"):
            storage.remove_release(selected["previous"])
