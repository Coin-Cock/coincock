"""Write and read service lifecycle records from the deployment layer."""

from collections import deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from pwd import getpwuid
import re
import shlex
import subprocess
import sys


DIRECTORY = Path("/var/log/coincock")


def write_record(unit, language, event, *, exit_code=None, actor=None, signal=None,
                 unauthorized=None, password_entered=None, timestamp=None, **details):
    catalog = Path(__file__).with_name("i18n") / f"{language}.json"
    messages = json.loads(catalog.read_text(encoding="utf-8"))["lifecycle"]
    if "update_phase" in details:
        details["update_reason"] = messages[f"update_phase_{details['update_phase']}"]
    detail = messages[event].format(
        actor=actor or messages["unknown"], signal=signal or messages["unknown"], **details,
    )
    tags = [messages["exit_code"].format(value=exit_code if exit_code is not None else "null")]
    if event.startswith(("cli_", "native_", "denied_")):
        password_key = {None: "password_unknown", True: "password_yes", False: "password_no"}
        tags.append(messages[password_key[password_entered]])
    if unauthorized:
        tags.append(messages["unauthorized"])
    if signal:
        tags.append(messages["signal"].format(value=signal))
    record = {
        "timestamp": (timestamp or datetime.now(timezone.utc)).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "language": language,
        "event": event,
        "actor": actor,
        "exit_code": exit_code,
        "signal": signal,
        "unauthorized": unauthorized,
        "password_entered": password_entered,
        "invocation_id": os.environ.get("INVOCATION_ID"),
        "detail": f"{detail} {' '.join(f'[{tag}]' for tag in tags)}",
        **details,
    }
    payload = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
    fd = os.open(DIRECTORY / f"{unit}.jsonl", os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
    try:
        os.write(fd, payload)
    finally:
        os.close(fd)


def control(service, action):
    actor = os.environ.get("SUDO_USER") or getpwuid(os.getuid()).pw_name
    operator = "coincock-ops-stb" if service.unit == "coincock-stable.service" else "coincock-ops"
    result = subprocess.run(["/usr/bin/systemctl", "--no-pager", action, service.unit])
    write_record(
        service.unit, service.language, f"cli_{action}", actor=actor,
        unauthorized=actor != operator, command_exit_code=result.returncode,
        password_entered=None if "SUDO_USER" in os.environ else False,
    )
    result.check_returncode()


def elevate(service, executable, action, arguments):
    sudo = ["/usr/bin/sudo", "-n"]
    if action in {"start", "stop", "restart"}:
        allowed = subprocess.run(
            [*sudo, "-l", "--", executable, *arguments],
            stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8",
        )
        if allowed.returncode:
            import syslog
            syslog.openlog("coincock-control")
            syslog.syslog(syslog.LOG_NOTICE, json.dumps({"unit": service.unit, "action": action}))
            print(allowed.stderr or allowed.stdout, end="", file=sys.stderr)
            raise SystemExit(allowed.returncode)
    os.execv(sudo[0], [*sudo, "--", executable, *arguments])


def known_sudo_operations(unit, language):
    """Record sudo's observed command requests separately from service outcomes."""
    journal = subprocess.run(
        ["/usr/bin/journalctl", "--since=-2min", "-n", "250", "-o", "json", "--no-pager",
         "_EXE=/usr/bin/sudo", "+", "SYSLOG_IDENTIFIER=coincock-control"],
        capture_output=True, encoding="utf-8", timeout=3,
    )
    if journal.returncode:
        return
    unit_names = {unit, unit.removesuffix(".service")}
    operator = "coincock-ops-stb" if unit == "coincock-stable.service" else "coincock-ops"
    with (DIRECTORY / f"{unit}.jsonl").open(encoding="utf-8") as stream:
        recent = {json.loads(line).get("journal_cursor") for line in deque(stream, maxlen=500) if line.endswith("\n")}
    for line in journal.stdout.splitlines():
        entry = json.loads(line)
        cursor = entry["__CURSOR"]
        if cursor in recent:
            continue
        if entry.get("SYSLOG_IDENTIFIER") == "coincock-control":
            try:
                request = json.loads(entry["MESSAGE"])
                actor = getpwuid(int(entry["_UID"])).pw_name
            except (KeyError, ValueError, TypeError):
                continue
            if not isinstance(request, dict):
                continue
            action = request.get("action")
            if request.get("unit") == unit and action in {"start", "stop", "restart"}:
                phase = {"start": "start", "stop": "exit", "restart": "restart"}[action]
                write_record(
                    unit, language, f"denied_{phase}", action=action,
                    actor=actor, unauthorized=True,
                    password_entered=False, journal_cursor=cursor,
                    timestamp=datetime.fromtimestamp(int(entry["__REALTIME_TIMESTAMP"]) / 1_000_000, timezone.utc),
                )
                recent.add(cursor)
            continue
        prefix, marker, command = entry.get("MESSAGE", "").partition("COMMAND=")
        actor = re.match(r"\s*([A-Za-z0-9_.-]+)\s*:", prefix)
        if not marker or not actor:
            continue
        try:
            executable, *args = shlex.split(command)
        except ValueError:
            continue
        args = [arg for arg in args if arg not in {"--", "--no-pager", "--no-block", "-q", "--quiet"}]
        if not args or args[0] not in {"start", "stop", "restart", "try-restart", "reload-or-restart", "kill"}:
            continue
        user = actor[1]
        outcome = prefix.lower()
        password_entered = True if "incorrect password attempt" in outcome else None
        denied = password_entered or any(text in outcome for text in (
            "not in sudoers", "command not allowed", "a password is required",
        ))
        if executable in {"/usr/bin/systemctl", "/bin/systemctl"}:
            if not unit_names.intersection(args[1:]):
                continue
            event_type = "native"
        elif executable in {"/usr/local/bin/coincock", "/usr/local/libexec/coincock-stable"}:
            stable = executable.endswith("coincock-stable") or user == "coincock-ops-stb"
            if not denied or stable != (unit == "coincock-stable.service"):
                continue
            event_type = "denied"
        else:
            continue

        phase = "restart"
        if args[0] == "start":
            phase = "start"
        elif args[0] in {"stop", "kill"}:
            phase = "exit"
        write_record(
            unit, language, f"{event_type}_{phase}",
            actor=user, action=args[0], unauthorized=bool(denied or user != operator),
            password_entered=password_entered, journal_cursor=cursor,
            timestamp=datetime.fromtimestamp(int(entry["__REALTIME_TIMESTAMP"]) / 1_000_000, timezone.utc),
        )
        recent.add(cursor)


def scan_sudo(unit, language):
    import fcntl

    try:
        with (DIRECTORY / f"{unit}.jsonl").open(encoding="utf-8") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            known_sudo_operations(unit, language)
    except (OSError, ValueError, subprocess.SubprocessError):
        # Supplementary sudo evidence must never prevent a service event from being recorded.
        return


def show(unit, language, *, full):
    scan_sudo(unit, language)
    path = DIRECTORY / f"{unit}.jsonl"
    print(f"\n{path}\n")
    with path.open(encoding="utf-8") as stream:
        for line in stream if full else deque(stream, maxlen=100):
            if not line.endswith("\n"):
                break
            record = json.loads(line)
            text = f"{record['timestamp']} {record['detail']}"
            print("".join(char if char.isprintable() else " " for char in text))


def update_exit_context(unit, exit_code):
    invocation = os.environ.get("INVOCATION_ID")
    if not invocation:
        return "systemd_exit", {}
    with (DIRECTORY / f"{unit}.jsonl").open("rb") as stream:
        size = os.fstat(stream.fileno()).st_size
        if size > 256 * 1024:
            stream.seek(size - 256 * 1024 - 1)
            if stream.read(1) != b"\n":
                stream.readline()
        for line in reversed(stream.readlines()):
            if not line.endswith(b"\n"):
                continue
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if not isinstance(record, dict) or record.get("invocation_id") != invocation:
                continue
            event = record.get("event")
            if exit_code == 0 and event in {"update_exit", "update_rollback_exit"}:
                return f"systemd_{event}", {key: record[key] for key in ("version", "update_id")}
            if event in {"update_boot_ready", "update_install_failed", "update_rollback_stop_failed"}:
                break
            if event == "update_boot_attempt":
                return "systemd_update_boot_failed", {
                    key: record[key] for key in ("version", "update_id", "update_phase")
                }
            if event in {"update_stop_requested", "update_combined_stop_requested", "update_rollback_stop_requested"}:
                return "systemd_update_interrupted", {key: record[key] for key in ("version", "update_id")}
    return "systemd_exit", {}


def systemd_event(unit, phase, language):
    scan_sudo(unit, language)
    if phase == "started":
        restarts = subprocess.run(
            ["/usr/bin/systemctl", "show", "--property=NRestarts", "--value", unit],
            capture_output=True, text=True,
        )
        automatic = restarts.returncode == 0 and restarts.stdout.strip().isdigit() and int(restarts.stdout) > 0
        write_record(unit, language, "systemd_auto" if automatic else "systemd_start")
    elif phase == "stopped":
        status = os.environ.get("EXIT_STATUS")
        kind = os.environ.get("EXIT_CODE")
        result = os.environ.get("SERVICE_RESULT") or "unknown"
        exit_code = int(status) if kind == "exited" and status and status.isdecimal() else None
        event, context = update_exit_context(unit, exit_code)
        write_record(
            unit, language, event, exit_code=exit_code,
            signal=status if kind in {"killed", "dumped"} else None,
            result=result, **context,
        )


if __name__ == "__main__":
    systemd_event(*sys.argv[1:])
