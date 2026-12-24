
from main_app.log_text import log_message
from main_app.frontend_i18n import frontend_i18n as fi18n
# exchanges/utils.py | Shared utilities and adapter factory
import importlib
import logging
import os
import queue
import re
import traceback
from contextvars import ContextVar
from decimal import Decimal, ROUND_FLOOR
from datetime import datetime, timezone
from uuid import uuid4

from main_modules.module_record_id import is_formal_record_id
from main_app.log_text import render_log_text
from main_app.rotating_json_logs import RotatingJsonLogs

# Base utilities

GLOBAL_RATE_LIMIT_TS = 0


def get_log_now_utc():
    return datetime.now(timezone.utc)


def format_log_time_utc(value=None, *, include_milliseconds=True):
    target = get_log_now_utc() if value is None else value
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    else:
        target = target.astimezone(timezone.utc)

    text = target.strftime('%H:%M:%S.%f' if include_milliseconds else '%H:%M:%S')
    return text[:-3] if include_milliseconds else text


def format_log_time_iso_utc(value=None):
    target = get_log_now_utc() if value is None else value
    if target.tzinfo is None:
        target = target.replace(tzinfo=timezone.utc)
    else:
        target = target.astimezone(timezone.utc)
    return target.isoformat().replace("+00:00", "Z")

def flag_rate_limit():
    """Record an API rate-limit event."""
    global GLOBAL_RATE_LIMIT_TS
    GLOBAL_RATE_LIMIT_TS = time.time()
    print("[System] API Rate Limit Triggered!") # Optional console output

# Default market-feed mode
FEED_MODE = 'SAVER'

from collections import deque
import threading
import time

import sys

_SCIENTIFIC_NOTATION_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])([+-]?(?:\d+\.\d*|\d*\.\d+|\d+)[eE][+-]?\d+)(?![A-Za-z0-9_])"
)
_LOG_SOURCE_PREFIX_PATTERN = re.compile(r"^\[([^\]]+)\]\s+(.*)$", re.DOTALL)
_LOGGING_LINE_SOURCE_PREFIX_PATTERN = re.compile(
    r"^([A-Z]+):([^:]+):\[([^\]]+)\]\s+(.*)$",
    re.DOTALL,
)
_DYNAMIC_LOG_SOURCE_LOCK = threading.Lock()
_DYNAMIC_LOG_SOURCE_RESOLVERS = {}
_ORIGINAL_LOG_RECORD_FACTORY = logging.getLogRecordFactory()
_RUNTIME_LOG_TAG: ContextVar[str] = ContextVar("runtime_log_tag", default="")

_TASK_LOG_PREFIX_MAP = {
    "alert": "ALERT",
    "break_even": "BE",
    "chase": "CHASE",
    "cond": "COND",
    "controlprocess": "CTRL",
    "flip": "FLIP",
    "limit_in_exchange": "LIMIT",
    "manual_entry": "MANUAL",
    "manual_exit": "MANUAL_EXIT",
    "pm_alert": "PM-ALERT",
    "sm_alert": "SM-ALERT",
    "pm_break_even": "PM-BE",
    "pm_chase": "PM-CHASE",
    "pm_limit": "PM-LIMIT",
    "pm_signal": "PM-SIGNAL",
    "pm_trail": "PM-TRAIL",
    "pm_btd": "PM-BTD",
    "pm_twap": "PM-TWAP",
    "pm_twbp": "PM-TWBP",
    "pm_wick": "PM-WICK",
    "signal": "SIGNAL",
    "strangle": "STR",
    "trail": "TRAIL",
    "btd": "BTD",
    "twap": "TWAP",
    "twbp": "TWBP",
    "wick": "WICK",
    "plan_both_CPM": "CPM",
    "plan_both_gc": "GC",
    "plan_both_grid01": "GRID01",
    "plan_both_grid02": "GRID02",
    "plan_both_handoff": "HANDOFF",
    "plan_both_Scaled": "SCALED",
    "plan_both_CFswing01": "CFSWING01",
    "plan_both_CFswing02": "CFSWING02",
}


def set_runtime_log_tag(tag):
    return _RUNTIME_LOG_TAG.set(str(tag or "").strip())


def reset_runtime_log_tag(token):
    if token is None:
        return
    try:
        _RUNTIME_LOG_TAG.reset(token)
    except Exception:
        pass


def get_runtime_log_tag():
    return str(_RUNTIME_LOG_TAG.get() or "").strip()


def build_task_runtime_log_tag(source_name, task_id):
    source_text = str(source_name or "").strip()
    prefix = _TASK_LOG_PREFIX_MAP.get(source_text, source_text.upper())
    raw_task_id = str(task_id or "").strip()
    suffix = raw_task_id
    if prefix and suffix:
        return f"{prefix}-{suffix}"
    return prefix or suffix or "SYS"


def _scientific_to_plain_text(raw_number: str) -> str:
    text = str(raw_number or "").strip()
    if not text:
        return text
    try:
        normalized = format(Decimal(text), "f")
    except Exception:
        return text
    if "." in normalized:
        normalized = normalized.rstrip("0").rstrip(".")
    if normalized in {"", "-0"}:
        return "0"
    return normalized


def normalize_log_numeric_notation(message):
    text = str(message or "")
    if "e" not in text and "E" not in text:
        return text
    return _SCIENTIFIC_NOTATION_PATTERN.sub(
        lambda match: _scientific_to_plain_text(match.group(1)),
        text,
    )


def _normalize_dynamic_log_tags(raw_tags):
    if raw_tags is None:
        return []
    if isinstance(raw_tags, str):
        raw_items = [raw_tags]
    elif isinstance(raw_tags, (list, tuple, set)):
        raw_items = list(raw_tags)
    else:
        raw_items = [raw_tags]

    normalized = []
    seen = set()
    for item in raw_items:
        text = str(item or "").strip()
        if not text or text in seen:
            continue
        normalized.append(text)
        seen.add(text)
    return normalized


def register_dynamic_log_source(scope_key, logger_names, resolver):
    scope_text = str(scope_key or "").strip()
    if not scope_text or not callable(resolver):
        return
    normalized_logger_names = tuple(
        str(name or "").strip() for name in (logger_names or []) if str(name or "").strip()
    )
    if not normalized_logger_names:
        return
    with _DYNAMIC_LOG_SOURCE_LOCK:
        _DYNAMIC_LOG_SOURCE_RESOLVERS[scope_text] = {
            "logger_names": normalized_logger_names,
            "resolver": resolver,
        }


def unregister_dynamic_log_source(scope_key):
    scope_text = str(scope_key or "").strip()
    if not scope_text:
        return
    with _DYNAMIC_LOG_SOURCE_LOCK:
        _DYNAMIC_LOG_SOURCE_RESOLVERS.pop(scope_text, None)


def resolve_dynamic_log_source_tag(logger_name):
    logger_text = str(logger_name or "").strip()
    if not logger_text:
        return ""
    with _DYNAMIC_LOG_SOURCE_LOCK:
        resolver_items = list(_DYNAMIC_LOG_SOURCE_RESOLVERS.values())

    matched_tags = []
    for item in resolver_items:
        logger_names = item.get("logger_names") or ()
        if logger_text not in logger_names:
            continue
        resolver = item.get("resolver")
        try:
            tags = _normalize_dynamic_log_tags(resolver())
        except Exception:
            tags = []
        matched_tags.extend(tags)

    matched_tags = _normalize_dynamic_log_tags(matched_tags)
    if len(matched_tags) == 1:
        return matched_tags[0]
    return ""


def _render_logging_exception_message(record) -> str:
    exc_info = getattr(record, "exc_info", None)
    exc_value = exc_info[1] if isinstance(exc_info, tuple) and len(exc_info) >= 2 else None

    parts = []
    exc_text = str(getattr(record, "exc_text", "") or "").strip().lower()
    if exc_text:
        parts.append(exc_text)

    exc_message = str(exc_value or "").strip().lower()
    if exc_message:
        parts.append(exc_message)

    if exc_value is not None:
        try:
            formatted = "".join(traceback.format_exception_only(type(exc_value), exc_value)).strip().lower()
        except Exception:
            formatted = ""
        if formatted:
            parts.append(formatted)

    normalized = []
    seen = set()
    for item in parts:
        if not item or item in seen:
            continue
        normalized.append(item)
        seen.add(item)
    return "\n".join(normalized)


def _is_benign_websocket_close_noise(record, exc_message: str = "") -> bool:
    logger_name = str(getattr(record, "name", "") or "").strip()
    if logger_name != "websockets.client":
        return False

    rendered_message = str(record.getMessage() or "").strip().lower()
    if rendered_message != "keepalive ping failed":
        return False

    text = str(exc_message or "").strip().lower() or _render_logging_exception_message(record)
    if not text:
        return False

    return (
        "connectionclosedok" in text
        or "sent 1000 (ok); then received 1000 (ok)" in text
    )


def _maybe_simplify_logging_noise(record, source_tag: str) -> bool:
    logger_name = str(getattr(record, "name", "") or "").strip()
    if logger_name != "websockets.client":
        return False

    rendered_message = str(record.getMessage() or "").strip().lower()
    if rendered_message != "keepalive ping failed":
        return False

    exc_message = _render_logging_exception_message(record)

    if "keepalive ping timeout" not in exc_message or "no close frame received" not in exc_message:
        return False

    simplified_message = log_message('exchanges_utils.maybe_simplify_logging_noise_01')
    effective_source_tag = source_tag or "FEED"
    if effective_source_tag:
        simplified_message = f"[{effective_source_tag}] {simplified_message}"
        record._dynamic_source_prefixed = True

    record.msg = simplified_message
    record.args = ()
    record.exc_info = None
    record.exc_text = None
    record.stack_info = None
    return True


def _dynamic_log_record_factory(*args, **kwargs):
    record = _ORIGINAL_LOG_RECORD_FACTORY(*args, **kwargs)
    raw_message = record.getMessage()
    localized_message = render_log_text(raw_message)
    if localized_message != raw_message:
        record.msg = localized_message
        record.args = ()
    try:
        if not getattr(record, "_dynamic_source_prefixed", False):
            source_tag = resolve_dynamic_log_source_tag(getattr(record, "name", ""))
            if not source_tag:
                source_tag = get_runtime_log_tag()
            if _maybe_simplify_logging_noise(record, source_tag):
                return record
            if source_tag:
                rendered_message = record.getMessage()
                if not _LOG_SOURCE_PREFIX_PATTERN.match(str(rendered_message or "").strip()):
                    record.msg = f"[{source_tag}] {rendered_message}"
                    record.args = ()
                    record._dynamic_source_prefixed = True
    except Exception:
        pass
    return record


logging.setLogRecordFactory(_dynamic_log_record_factory)


class _BenignWebsocketNoiseFilter(logging.Filter):
    def filter(self, record):
        try:
            return not _is_benign_websocket_close_noise(record)
        except Exception:
            return True


_websockets_client_logger = logging.getLogger("websockets.client")
if not any(isinstance(item, _BenignWebsocketNoiseFilter) for item in _websockets_client_logger.filters):
    _websockets_client_logger.addFilter(_BenignWebsocketNoiseFilter())

def _fmt_tid(task_id):
    """Format task IDs with their strategy name and final six characters, preserving complete IDs where possible."""
    raw = str(task_id) if task_id else "SYS"
    if is_formal_record_id(raw):
        return raw
    
    # 0. Return short IDs directly.
    if len(raw) <= 15:
        return raw

    # 1. Prefer underscore splitting for IDs such as GRID_Strategy_ID.
    if '_' in raw:
        parts = raw.split('_')
        prefix = "_".join(parts[:-1])
        suffix = parts[-1][-6:]
        return f"{prefix}_{suffix}"

    # 2. Handle hyphen-separated UUIDs.
    if '-' in raw:
        parts = raw.split('-')
        
        # Determine whether each segment is hexadecimal.
        # Hexadecimal characters: 0-9, a-f, A-F
        def is_hex(s):
            return all(c in '0123456789abcdefABCDEF' for c in s)
            
        non_hex_parts = []
        for p in parts:
            # Treat non-hexadecimal segments such as CHASE or Strategy as name components.
            if not is_hex(p):
                non_hex_parts.append(p)
        
        prefix = "-".join(non_hex_parts)
        suffix = raw[-6:] # Always use the final six characters of the entire ID.
        
        if prefix:
            return f"{prefix}-{suffix}"
        else:
            # For a pure hexadecimal UUID, return only the suffix.
            return suffix
            
    # 3. Other long IDs without separators
    return raw[-6:]

def dlog(task_id, msg):
    """Write a timestamped task log."""
    t = format_log_time_utc()
    raw_tid = str(task_id or "").strip()
    if not raw_tid or raw_tid.upper() == "SYS":
        raw_tid = get_runtime_log_tag() or raw_tid or "SYS"
    tid_fmt = _fmt_tid(raw_tid)
    
    # console output only (LogManager will capture this via StreamCapture)
    print(f"[{t}] [{tid_fmt}] {render_log_text(msg)}")


def position_log(
    action,
    exchange,
    account,
    market_type,
    *,
    symbol=None,
    side=None,
    scene=None,
    final_source=None,
    error=None,
):
    parts = [
        str(action or "").strip() or log_message('exchanges_utils.position_log_08'),
        log_message('exchanges_utils.position_log_07', f"{str(exchange or '').strip().lower()}", f"{str(account or '').strip()}"),
        log_message('exchanges_utils.position_log_06', f"{str(market_type or '').strip().upper()}"),
    ]

    symbol_text = str(symbol or "").strip()
    if symbol_text:
        parts.append(log_message('exchanges_utils.position_log_05', f"{symbol_text}"))

    side_text = str(side or "").strip().upper()
    if side_text:
        parts.append(log_message('exchanges_utils.position_log_04', f"{side_text}"))

    scene_text = str(scene or "").strip()
    if scene_text:
        parts.append(log_message('exchanges_utils.position_log_03', f"{scene_text}"))

    final_source_text = str(final_source or "").strip()
    if final_source_text:
        parts.append(log_message('exchanges_utils.position_log_02', f"{final_source_text}"))

    error_text = str(error or "").strip()
    if error_text:
        parts.append(log_message('exchanges_utils.position_log_01', f"{error_text}"))

    dlog("POSITION", " | ".join(parts))

class StreamCapture:
    """Capture stdout/stderr and forward output to LogManager."""
    def __init__(self, original_stream, *, buffer_lines=False):
        self.original_stream = original_stream
        self._pending_line = threading.local() if buffer_lines else None
    
    def write(self, message):
        normalized_message = normalize_log_numeric_notation(render_log_text(message))
        # 1. Write to the original console without letting encoding errors interrupt strategies.
        try:
            self.original_stream.write(normalized_message)
            self.original_stream.flush()
        except UnicodeEncodeError:
            try:
                buffer = getattr(self.original_stream, "buffer", None)
                if buffer is not None:
                    buffer.write(str(normalized_message).encode("utf-8", errors="replace"))
                    buffer.flush()
                else:
                    encoding = getattr(self.original_stream, "encoding", None) or "utf-8"
                    safe_message = str(normalized_message).encode(encoding, errors="replace").decode(encoding, errors="replace")
                    self.original_stream.write(safe_message)
                    self.original_stream.flush()
            except Exception:
                pass
        except Exception:
            pass
        
        captured = str(normalized_message)
        if self._pending_line is not None:
            # Tracebacks can write a single line in many separate pieces.
            captured = getattr(self._pending_line, "text", "") + captured
            captured, _, self._pending_line.text = captured.rpartition("\n")
        self._forward(captured)

    def _forward(self, message):
        msg_str = message.rstrip()
        if msg_str:
            # Parse dlog output: [HH:MM:SS.mmm] [TAG] RealMessage.
            # Regex: ^\[(\d{2}:\d{2}:\d{2}(?:\.\d+)?)\] \[([^\]]+)\] (.*)
            # Use re.DOTALL for multiline message bodies.
            match = re.match(r'^\[(\d{2}:\d{2}:\d{2}(?:\.\d+)?)\] \[([^\]]+)\] (.*)', msg_str, re.DOTALL)
            if match:
                # Extract the original fields from a dlog entry.
                _o_time, o_tag, o_msg = match.groups()
                LogManager.instance().add_log(o_msg, override_tag=o_tag)
            else:
                prefixed_match = _LOG_SOURCE_PREFIX_PATTERN.match(msg_str)
                if prefixed_match:
                    override_tag, override_msg = prefixed_match.groups()
                    LogManager.instance().add_log(override_msg, override_tag=override_tag)
                else:
                    logging_prefixed_match = _LOGGING_LINE_SOURCE_PREFIX_PATTERN.match(msg_str)
                    if logging_prefixed_match:
                        level_name, logger_name, override_tag, override_msg = logging_prefixed_match.groups()
                        LogManager.instance().add_log(
                            f"{level_name}:{logger_name}: {override_msg}",
                            override_tag=override_tag,
                        )
                    else:
                        # Ordinary system logs, such as Uvicorn output
                        LogManager.instance().add_log(msg_str)
            
    def flush(self):
        try:
            self.original_stream.flush()
        except Exception:
            pass
        if self._pending_line is not None:
            pending = getattr(self._pending_line, "text", "")
            self._pending_line.text = ""
            self._forward(pending)

def install_log_capture():
    """Install global log capture."""
    if not isinstance(sys.stdout, StreamCapture):
        sys.stdout = StreamCapture(sys.stdout)
    if not isinstance(sys.stderr, StreamCapture):
        sys.stderr = StreamCapture(sys.stderr, buffer_lines=True)

# Install capture hooks automatically.
install_log_capture()

# ---------------------------------------------------------
# Frontend/Backend precise restart markers
# X: written at startup before normal startup logs
# Y: written right before fuse-triggered shutdown
# ---------------------------------------------------------
LOG_MARKER_X_BOOT_START = "MARKER_X_BOOT_START"
LOG_MARKER_Y_FUSE_PRE_EXIT = "MARKER_Y_FUSE_PRE_EXIT"


def write_system_marker(marker_code: str):
    marker_text = str(marker_code or "").strip()
    if not marker_text:
        return
    LogManager.instance().add_log(
        f"[MARKER] {marker_text}",
        override_tag="MARKER",
        marker=marker_text,
    )

class LogManager:
    LOG_MAX_LEN = 2000 # Central log-retention limit
    
    _instance = None
    _lock = threading.Lock()

    @classmethod
    def instance(cls):
        if not cls._instance:
            with cls._lock:
                if not cls._instance:
                    cls._instance = cls()
        return cls._instance

    def __init__(self):
        self.logs = deque(maxlen=self.LOG_MAX_LEN)
        self.seq_counter = 0
        self.stream_id = uuid4().hex
        self.lock = threading.Lock()
        self.record_enabled = True
        self.transport_enabled = True
        self._disk_write_queue = queue.SimpleQueue()
        self._disk_write_epoch = 0
        self._disk_lock = threading.Lock()
        self._disk_writer_thread = threading.Thread(
            target=self._disk_write_loop,
            name="LogDiskWriter",
            daemon=True,
        )
        
        # Persistent log path
        import os
        self.log_file = os.path.join(os.getcwd(), 'data', 'system_logs.jsonl')
        self._log_storage = RotatingJsonLogs(self.log_file)
        self._ensure_data_dir()
        self._load_from_disk()
        self._disk_writer_thread.start()

    def set_record_enabled(self, enabled):
        with self.lock:
            self.record_enabled = bool(enabled)
        return self.record_enabled

    def is_record_enabled(self):
        with self.lock:
            return bool(self.record_enabled)

    def set_transport_enabled(self, enabled):
        with self.lock:
            self.transport_enabled = bool(enabled)
        return self.transport_enabled

    def is_transport_enabled(self):
        with self.lock:
            return bool(self.transport_enabled)

    def _ensure_data_dir(self):
        try:
            d = os.path.dirname(self.log_file)
            if not os.path.exists(d): os.makedirs(d)
        except: pass

    def _load_from_disk(self):
        """Restore retained logs on startup, sorting timestamps and resetting sequence numbers."""
        import json
        import sys
        try:
            last_lines = deque(self._log_storage.lines(), maxlen=self.LOG_MAX_LEN)
            if not last_lines:
                return
            
            # 2. Parse log objects.
            temp_list = []
            for line in last_lines:
                try:
                    line = line.strip()
                    if not line: continue
                    entry = json.loads(line)
                    temp_list.append(entry)
                except: continue
            
            # 3. Sort by UTC ISO timestamps to avoid VPS timezone and midnight issues.
            temp_list.sort(key=lambda x: (x.get('time_iso') or x.get('time', '00:00:00.000')).removesuffix('Z'))
            
            # 4. Assign negative sequence numbers to restored logs to isolate frontend caches.
            # Negative sequences distinguish restored entries after restart.
            count = len(temp_list)
            start_seq = -count 
            
            for i, entry in enumerate(temp_list):
                # Remap sequences to -N, -N+1, ..., -1.
                entry['seq'] = start_seq + i
                self.logs.append(entry)
                
            # New log sequences start at 1.
            self.seq_counter = 0
            
            sys.__stdout__.write(log_message('exchanges_utils.load_from_disk_02', f"{len(temp_list)}"))
            
        except Exception as e:
            sys.__stdout__.write(log_message('exchanges_utils.load_from_disk_01', f"{e}"))

    def _append_to_disk(self, entry):
        """Append one log entry."""
        import json
        try:
            self._log_storage.append(json.dumps(entry, ensure_ascii=False) + "\n")
        except: pass

    def _disk_write_loop(self):
        while True:
            item = self._disk_write_queue.get()
            if item is None:
                return
            epoch, entry = item
            with self._disk_lock:
                with self.lock:
                    if epoch != self._disk_write_epoch:
                        continue
                self._append_to_disk(entry)

    def add_log(self, msg, task_id=None, override_time=None, override_tag=None, marker=None):
        import re
        import json
        msg = normalize_log_numeric_notation(render_log_text(msg))

        if not self.is_record_enabled():
            return
        
        # Filter unwanted logs
        
        # 1. Frontend polling requests
        if "GET /tasks?active_only=true" in msg: return
        if "GET /system/logs" in msg: return
        
        # 2. Successful root and heartbeat responses
        if ('"GET / HTTP' in msg or '"OPTIONS / HTTP' in msg) and ' 200 OK' in msg:
            return

        # 3. Filter authentication logs.
        if "[Security]" in msg and (
            log_message("filters.security_rejected") in msg or log_message("filters.security_accepted") in msg
        ):
            return
        if "└──" in msg and log_message("filters.received") in msg and log_message("filters.unexpected") in msg:
            return

        # 4. Filter heartbeat logs.
        if "[HEARTBEAT]" in msg: return

        # 5. Filter harmless restart and shutdown noise only.
        # Uvicorn shutdown CancelledError usually includes a stack trace.
        # Require explicit asyncio/uvicorn context to avoid hiding business cancellations.
        if "asyncio.exceptions.CancelledError" in msg:
            if "uvicorn" in msg or "starlette" in msg or "asyncio/tasks.py" in msg:
                return

        # Filter Uvicorn shutdown messages that typically follow CancelledError.
        if "Application shutdown complete." in msg: return
        if "Finished server process" in msg: return
        if "Stopping reloader process" in msg: return

        with self.lock:
            self.seq_counter += 1
            current_utc = get_log_now_utc()
            
            # Prefer the explicit override used by dlog forwarding.
            if override_time:
                t_str = override_time
            else:
                t_str = format_log_time_utc(current_utc)
            
            if override_tag:
                tid_short = override_tag
            else:
                tid_short = _fmt_tid(task_id)
            
            entry = {
                "seq": self.seq_counter,
                "time": t_str,
                "time_iso": format_log_time_iso_utc(current_utc),
                "tag": tid_short,
                "msg": msg
            }
            if marker is not None:
                entry["marker"] = str(marker)
            disk_epoch = self._disk_write_epoch
            self.logs.append(entry)

        # Persist on a background thread to avoid blocking the event loop.
        self._disk_write_queue.put((disk_epoch, entry))

    def clear_logs(self):
        """Clear all logs from memory and disk."""
        import sys
        
        # 1. Clear data while holding the lock.
        with self._disk_lock, self.lock:
            self.logs.clear()
            self.seq_counter = 0 
            self.stream_id = uuid4().hex
            self._disk_write_epoch += 1
            
            # Clear the file under the lock to avoid concurrent write conflicts.
            try:
                self._log_storage.clear()
            except Exception as e:
                # Use sys.stdout directly here to avoid deadlocks.
                sys.__stdout__.write(log_message('exchanges_utils.clear_logs_03', f"{e}"))
                return

        # 2. Print and append a new entry after releasing the lock.
        # Write directly to the console without re-entering log capture.
        sys.__stdout__.write(log_message('exchanges_utils.clear_logs_02'))
        
        # 3. Append a confirmation log; reacquiring the lock is now safe.
        self.add_log(log_message('exchanges_utils.clear_logs_01'), override_tag="SYS")

    def get_logs(self, after_seq=-1, *, stream_id=None):
        """Return retained logs or the entries after a cursor from this stream."""
        with self.lock:
            # Current max seq
            current_max = self.logs[-1]['seq'] if self.logs else self.seq_counter
            
            if after_seq < 0 or stream_id != self.stream_id:
                raw_logs = list(self.logs)
            elif not self.logs:
                raw_logs = []
            elif after_seq < self.logs[0]['seq']:
                # The user is asking for logs older than our buffer holds, give them everything we have
                raw_logs = list(self.logs)
            else:
                # Find the cutoff in reverse order.
                idx = -1
                for i in range(len(self.logs) - 1, -1, -1):
                    if self.logs[i]['seq'] <= after_seq:
                        idx = i
                        break
                
                if idx == -1 and self.logs and self.logs[0]['seq'] > after_seq:
                     raw_logs = list(self.logs)
                else:
                    raw_logs = list(self.logs)[idx+1:]
            
            return {
                "items": raw_logs,
                "max_seq": current_max,
                "stream_id": self.stream_id,
            }

def adjust_quantity(quantity, step_size):
    """Round quantities down to the configured step."""
    if not step_size or float(step_size) == 0: return float(quantity)
    try:
        q = Decimal(str(quantity))
        s = Decimal(str(step_size))
        # Add a small epsilon to prevent floating-point flooring errors, such as 0.999999 becoming zero.
        return float(((q + Decimal("1e-12")) // s) * s)
    except:
        return float(quantity)

def align_price_to_tick(price, tick_size, *, rounding=ROUND_FLOOR):
    """Return an exact Decimal price aligned to the exchange tick."""
    value = Decimal(str(price))
    tick = Decimal(str(tick_size or 0))
    if not value.is_finite() or not tick.is_finite() or tick <= 0:
        return value
    return (value / tick).to_integral_value(rounding=rounding) * tick


def adjust_price(price, tick_size):
    """Round prices down to the configured tick."""
    return float(align_price_to_tick(price, tick_size))

def fmt_price(price):
    """Shorten prices for display and logs only."""
    try: return float(f"{price:.6g}")
    except: return price

# Adapter factory

async def get_exchange_adapter(exchange_name, account_name=None, market_type=None):
    """Build a Binance, Gate.io, Bybit, OKX, Bitget or Hyperliquid adapter; reject unavailable implementations."""
    ex_name = str(exchange_name).lower()
    market_type_upper = str(market_type or "").strip().upper()
    
    # Map exchange names to module and class names.
    mapping = {
        'binance':      ('.futures.binance', 'BinanceAdapter'),
        'gateio':       ('.futures.gateio', 'GateIOAdapter'),
        'okx':          ('.futures.okx', 'OKXAdapter'),
        'bybit':        ('.futures.bybit', 'BybitAdapter'),
        'hyperliquid':  ('.futures.hyperliquid', 'HyperliquidAdapter'),
        'bitget':       ('.futures.bitget', 'BitgetAdapter')
    }

    if market_type_upper in {'SPOT', 'CASH'}:
        spot_mapping = {
            'binance': ('.spots.binance', 'SpotBinanceAdapter'),
            'gateio': ('.spots.gateio', 'SpotGateIOAdapter'),
            'okx': ('.spots.okx', 'SpotOKXAdapter'),
            'bybit': ('.spots.bybit', 'SpotBybitAdapter'),
            'hyperliquid': ('.spots.hyperliquid', 'SpotHyperliquidAdapter'),
            'bitget': ('.spots.bitget', 'SpotBitgetAdapter'),
        }
        if ex_name in spot_mapping:
            mapping[ex_name] = spot_mapping[ex_name]

    if ex_name not in mapping:
        raise ValueError(fi18n('ui.backend.text.utils_get_exchange_adapter_001', {'p0': str(exchange_name)}))

    module_name, class_name = mapping[ex_name]

    try:
        # Import the exchange module dynamically, such as exchanges.futures.binance.
        module = importlib.import_module(module_name, package=__package__)
        
        # Resolve the adapter class.
        if not hasattr(module, class_name):
            raise AttributeError(fi18n('ui.backend.text.utils_get_exchange_adapter_002', {'p0': str(module_name), 'p1': str(class_name)}))
        
        adapter_class = getattr(module, class_name)
        return adapter_class(account_name)

    except (ImportError, AttributeError) as e:
        # Optional debug output for adapter import failures.
        detail = str(e).strip()
        if detail:
            raise ValueError(fi18n('ui.backend.text.utils_get_exchange_adapter_003', {'p0': str(ex_name), 'p1': str(detail)})) from e
        raise ValueError(fi18n('ui.backend.text.utils_get_exchange_adapter_004', {'p0': str(ex_name)})) from e
    except Exception as e:
        raise ValueError(fi18n('ui.backend.text.utils_get_exchange_adapter_005', {'p0': str(ex_name), 'p1': str(str(e))})) from e

