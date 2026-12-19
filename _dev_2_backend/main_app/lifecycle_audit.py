"""Write application restart events to the service lifecycle log."""

from collections import deque
from datetime import datetime, timezone
import json
import os
from pathlib import Path

from main_app.log_language import get_log_language
from main_app.log_text import log_message


_configured_path = os.environ.get("COINCOCK_LIFECYCLE_LOG")
LOG_PATH = Path(_configured_path) if _configured_path else Path(__file__).resolve().parents[1] / "data" / "lifecycle.jsonl"


def record_restart(reason):
    record_event(reason, exit_code=0)


def record_event(reason, *, exit_code=None, **details):
    try:
        _record(reason, exit_code, details)
    except OSError as exc:
        print(log_message("lifecycle_audit.write_failed", exc))


def _record(reason, exit_code, details):
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
        "language": get_log_language(),
        "event": reason,
        "actor": None,
        "exit_code": exit_code,
        "signal": None,
        "unauthorized": None,
        "password_entered": None,
        "invocation_id": os.environ.get("INVOCATION_ID"),
        "detail": log_message(f"lifecycle_audit.{reason}", **details),
        **details,
    }
    flags = os.O_WRONLY | os.O_APPEND
    if not _configured_path:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        flags |= os.O_CREAT
    flags |= getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(LOG_PATH, flags, 0o600)
    try:
        os.write(fd, (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)


def read_logs(after_seq):
    items = deque(maxlen=500)
    try:
        stream = LOG_PATH.open("rb")
    except FileNotFoundError:
        return {"items": [], "max_seq": 0}
    with stream:
        max_seq = os.fstat(stream.fileno()).st_size
        if 0 < after_seq <= max_seq:
            stream.seek(after_seq - 1)
            if stream.read(1) != b"\n":
                stream.seek(0)
        while line := stream.readline():
            if not line.endswith(b"\n"):
                break
            record = json.loads(line.decode("utf-8"))
            items.append({
                "seq": stream.tell(),
                "time_iso": record["timestamp"],
                "time": record["timestamp"][11:23],
                "tag": "LIFE",
                "msg": record["detail"],
            })
    return {"items": list(items), "max_seq": items[-1]["seq"] if items else max(0, min(after_seq, max_seq))}
