"""Persistent daily equity snapshots for holdings statistics."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


class EquitySnapshotStore:
    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS equity_snapshots "
                "(snapshot_date TEXT PRIMARY KEY NOT NULL, payload TEXT NOT NULL)"
            )
            yield db

    def records(self):
        with self._connect() as db:
            records = []
            for (payload,) in db.execute("SELECT payload FROM equity_snapshots ORDER BY snapshot_date"):
                row = json.loads(payload)
                records.append({
                    **row,
                    "totalEquity": row["total_equity"],
                    "visualScope": row["visual_scope"],
                    "accountIds": row["account_ids"],
                    "accountNames": row["account_names"],
                })
            return records

    def contains(self, snapshot_date):
        with self._connect() as db:
            return db.execute(
                "SELECT 1 FROM equity_snapshots WHERE snapshot_date = ?", (snapshot_date,)
            ).fetchone() is not None

    def add(self, record):
        with self._connect() as db:
            return bool(db.execute(
                "INSERT INTO equity_snapshots VALUES (?, ?) ON CONFLICT(snapshot_date) DO NOTHING",
                (record["date"], json.dumps(record, ensure_ascii=False, allow_nan=False)),
            ).rowcount)

    def clear(self):
        with self._connect() as db:
            return db.execute("DELETE FROM equity_snapshots").rowcount

    def keep_from(self, start_date):
        with self._connect() as db:
            removed = db.execute(
                "DELETE FROM equity_snapshots WHERE snapshot_date < ?", (start_date,)
            ).rowcount
            remaining = db.execute("SELECT COUNT(*) FROM equity_snapshots").fetchone()[0]
            return removed, remaining
