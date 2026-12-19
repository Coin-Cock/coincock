"""Persist request identity and the outcome of each funds operation."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path


class FundOperationRequests:
    def __init__(self, path: Path):
        self.path = path

    def claim(self, request_id: str, fingerprint: str):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS fund_requests ("
                "request_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, outcome TEXT)"
            )
            inserted = db.execute(
                "INSERT INTO fund_requests (request_id, fingerprint) VALUES (?, ?) "
                "ON CONFLICT(request_id) DO NOTHING",
                (request_id, fingerprint),
            )
            if inserted.rowcount:
                return None
            existing, outcome = db.execute(
                "SELECT fingerprint, outcome FROM fund_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            return existing, json.loads(outcome) if outcome is not None else None

    def finish(self, request_id: str, status: int, body) -> None:
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.execute(
                "UPDATE fund_requests SET outcome = ? WHERE request_id = ?",
                (json.dumps([status, body], ensure_ascii=False, allow_nan=False), request_id),
            )
