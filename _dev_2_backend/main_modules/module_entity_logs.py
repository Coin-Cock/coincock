"""Read a single process's retained logs without changing the main log stream."""

import json
from datetime import datetime, timezone
from pathlib import Path


def log_identity(log):
    return tuple(log.get(key) for key in ("time_iso", "time", "tag", "msg", "marker"))


def matches_record(log, record_id):
    tag = str(log.get("tag") or "")
    return tag == record_id or tag.endswith(f"-{record_id}")


def collect_child_ids(record_id, tasks):
    descendants = set()
    frontier = {record_id}
    while frontier:
        children = {
            str(task_id) for task_id, task in tasks.items()
            if task.get("parent_id") in frontier
        } - descendants - {record_id}
        descendants.update(children)
        frontier = children
    return descendants


def build_entity_log_snapshot(kind, record_id, tasks, manager):
    snapshot_time = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    child_ids = collect_child_ids(record_id, tasks) if kind == "plan" else set()
    record_ids = {record_id, *child_ids}
    unique = {}

    def collect(log):
        if any(matches_record(log, item) for item in record_ids):
            unique[log_identity(log)] = log

    # The on-disk history can exceed the live transport buffer. Include queued
    # entries from memory as well, deduplicating independently of sequence resets.
    memory = manager.get_logs(-1)["items"]
    path = Path(manager.log_file)
    if path.exists():
        with path.open("r", encoding="utf-8") as stream:
            for line in stream:
                if not line.endswith("\n"):
                    break
                if line.strip():
                    collect(json.loads(line))
    for log in memory:
        collect(log)

    return {
        "items": sorted(unique.values(), key=lambda log: log.get("time_iso", "")),
        "child_ids": sorted(child_ids),
        "snapshot_time": snapshot_time,
    }


def build_monitor_log_snapshot(tag, get_logs, storage, recent):
    snapshot_time = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    memory = get_logs(-1, transport_enabled=None if recent else True)["items"]
    unique = {}

    def collect(log):
        if log.get("tag") != tag:
            return
        if "message" in log:
            log = {**log, "msg": log["message"]}
        unique[log_identity(log)] = log

    if not recent:
        for line in storage.lines():
            if line.endswith("\n") and line.strip():
                collect(json.loads(line))
    for log in memory:
        collect(log)
    return {
        "items": sorted(unique.values(), key=lambda log: log.get("time_iso", "")),
        "child_ids": [],
        "snapshot_time": snapshot_time,
    }
