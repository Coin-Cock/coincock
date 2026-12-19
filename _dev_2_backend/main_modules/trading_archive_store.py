"""SQLite storage and transactions for related trading archives."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from threading import RLock, local


DATABASE_PATH = Path(os.environ.get(
    "TRADING_ARCHIVE_DB_PATH",
    Path(__file__).resolve().parents[1] / "data" / "trading_archive.sqlite3",
))
LOCK = RLock()
_current = local()


@contextmanager
def transaction():
    if getattr(_current, "connection", None) is not None:
        yield _current.connection
        return
    with LOCK:
        DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(DATABASE_PATH)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS archive_rows (
                collection TEXT NOT NULL, partition TEXT NOT NULL,
                id TEXT NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY(collection, partition, id)
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS history_match_groups (
                match_key TEXT NOT NULL, record_id TEXT NOT NULL,
                PRIMARY KEY(match_key, record_id)
            ) WITHOUT ROWID""")
            db.execute("CREATE INDEX IF NOT EXISTS history_match_record ON history_match_groups(record_id)")
            db.execute("""CREATE TABLE IF NOT EXISTS history_chronology (
                record_id TEXT PRIMARY KEY NOT NULL, record_time REAL NOT NULL
            ) WITHOUT ROWID""")
            db.execute("CREATE INDEX IF NOT EXISTS history_time ON history_chronology(record_time, record_id)")
            db.execute("""CREATE INDEX IF NOT EXISTS ledger_history_source
                ON archive_rows(partition, json_extract(payload, '$.source_history_record_id'))
                WHERE collection='ledger_records'""")
            db.execute("BEGIN IMMEDIATE")
            _current.connection = db
            callbacks = []
            _current.callbacks = callbacks
            try:
                yield db
            finally:
                _current.connection = None
                _current.callbacks = None
    for callback in callbacks:
        callback()


def after_commit(callback):
    callbacks = getattr(_current, "callbacks", None)
    if callbacks is None:
        callback()
    else:
        callbacks.append(callback)


def _encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def get(collection, item_id, partition=""):
    with transaction() as db:
        row = db.execute(
            "SELECT payload FROM archive_rows WHERE collection=? AND partition=? AND id=?",
            (collection, partition, item_id),
        ).fetchone()
    return json.loads(row[0]) if row else None


def rows(collection, partition=""):
    with transaction() as db:
        values = db.execute(
            "SELECT payload FROM archive_rows WHERE collection=? AND partition=? ORDER BY rowid",
            (collection, partition),
        ).fetchall()
    return [json.loads(payload) for (payload,) in values]


def partitions(collection):
    with transaction() as db:
        return {partition for (partition,) in db.execute(
            "SELECT DISTINCT partition FROM archive_rows WHERE collection=?", (collection,)
        )}


def count(collection):
    with transaction() as db:
        return db.execute("SELECT COUNT(*) FROM archive_rows WHERE collection=?", (collection,)).fetchone()[0]


def ledger_records_by_source(ledger_id, source_ids):
    with transaction() as db:
        return [
            json.loads(payload)
            for source_id in source_ids if source_id
            for (payload,) in db.execute("""SELECT payload FROM archive_rows
                WHERE collection='ledger_records' AND partition=?
                AND json_extract(payload, '$.source_history_record_id')=?""", (ledger_id, source_id))
        ]


def put(collection, item_id, value, partition=""):
    with transaction() as db:
        db.execute(
            "INSERT INTO archive_rows VALUES (?, ?, ?, ?) "
            "ON CONFLICT(collection, partition, id) DO UPDATE SET payload=excluded.payload "
            "WHERE archive_rows.payload<>excluded.payload",
            (collection, partition, item_id, _encode(value)),
        )


def replace(collection, values, partition=""):
    encoded = {item_id: _encode(value) for item_id, value in values}
    with transaction() as db:
        current = dict(db.execute(
            "SELECT id, payload FROM archive_rows WHERE collection=? AND partition=?",
            (collection, partition),
        ))
        removed = current.keys() - encoded.keys()
        changed = [(collection, partition, key, value) for key, value in encoded.items() if current.get(key) != value]
        db.executemany(
            "DELETE FROM archive_rows WHERE collection=? AND partition=? AND id=?",
            ((collection, partition, key) for key in removed),
        )
        db.executemany(
            "INSERT INTO archive_rows VALUES (?, ?, ?, ?) "
            "ON CONFLICT(collection, partition, id) DO UPDATE SET payload=excluded.payload",
            changed,
        )
    return bool(removed or changed)


def put_history(record, match_keys, record_time):
    with transaction() as db:
        record_id = record["id"]
        put("history_processes", record_id, record)
        db.execute("INSERT INTO history_chronology VALUES (?, ?)", (record_id, record_time))
        db.executemany(
            "INSERT INTO history_match_groups VALUES (?, ?) ON CONFLICT DO NOTHING",
            ((key, record_id) for key in match_keys),
        )


def delete_history(record_ids):
    with transaction() as db:
        for record_id in record_ids:
            put("history_deleted", record_id, record_id)
            db.execute("DELETE FROM history_chronology WHERE record_id=?", (record_id,))
            db.execute("DELETE FROM history_match_groups WHERE record_id=?", (record_id,))
            db.execute("DELETE FROM archive_rows WHERE collection='history_processes' AND partition='' AND id=?", (record_id,))


def matching_history(match_keys):
    matching = {}
    with transaction() as db:
        for key in match_keys:
            for order, payload in db.execute("""
                SELECT r.rowid, r.payload FROM history_match_groups AS g
                JOIN archive_rows AS r ON r.collection='history_processes' AND r.partition='' AND r.id=g.record_id
                WHERE g.match_key=? ORDER BY r.rowid
            """, (key,)):
                matching[order] = payload
    return [json.loads(matching[order]) for order in sorted(matching)]


def history_page(descending, limit, offset):
    direction = "DESC" if descending else "ASC"
    with transaction() as db:
        return [json.loads(payload) for (payload,) in db.execute(f"""
            SELECT r.payload FROM history_chronology AS h INDEXED BY history_time
            CROSS JOIN archive_rows AS r ON r.collection='history_processes' AND r.partition='' AND r.id=h.record_id
            ORDER BY h.record_time {direction}, h.record_id {direction} LIMIT ? OFFSET ?
        """, (limit, offset))]


def history_count():
    with transaction() as db:
        return db.execute("SELECT COUNT(*) FROM history_chronology").fetchone()[0]
