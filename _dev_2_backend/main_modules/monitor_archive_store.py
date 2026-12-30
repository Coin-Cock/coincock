"""Indexed message archives and shared attachment references."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


def delete_unused_attachments(paths, media_dir):
    root = media_dir.resolve()
    count = size = 0
    for candidate in paths:
        try:
            path = Path(candidate).resolve()
            if root not in path.parents or not path.is_file():
                continue
            file_size = path.stat().st_size
            path.unlink()
        except OSError:
            continue
        count += 1
        size += file_size
        for parent in path.parents:
            if parent == root:
                break
            try:
                parent.rmdir()
            except OSError:
                break
    return {"deleted_media_count": count, "deleted_media_bytes": size}


class MonitorArchive:
    def __init__(self, path, source):
        self.path = path
        self.source = source

    @contextmanager
    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA auto_vacuum=FULL")
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("""CREATE TABLE IF NOT EXISTS messages (
                seq INTEGER PRIMARY KEY, record_id TEXT NOT NULL, account_id TEXT NOT NULL,
                object_key TEXT NOT NULL, received_at TEXT NOT NULL, payload TEXT NOT NULL
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS archive_record_id ON messages(record_id)")
            db.execute("CREATE INDEX IF NOT EXISTS archive_time ON messages(received_at)")
            db.execute("CREATE INDEX IF NOT EXISTS archive_account ON messages(account_id, received_at)")
            db.execute("CREATE INDEX IF NOT EXISTS archive_object ON messages(object_key, account_id)")
            db.execute("CREATE TABLE IF NOT EXISTS message_count (id INTEGER PRIMARY KEY CHECK(id=1), total INTEGER NOT NULL)")
            if db.execute("SELECT 1 FROM message_count WHERE id=1").fetchone() is None:
                db.execute("INSERT INTO message_count VALUES (1, 0) ON CONFLICT DO NOTHING")
                db.commit()
            db.execute("""CREATE TRIGGER IF NOT EXISTS archive_count_insert AFTER INSERT ON messages
                BEGIN UPDATE message_count SET total=total+1 WHERE id=1; END""")
            db.execute("""CREATE TRIGGER IF NOT EXISTS archive_count_delete AFTER DELETE ON messages
                BEGIN UPDATE message_count SET total=total-1 WHERE id=1; END""")
            db.execute("""CREATE TABLE IF NOT EXISTS attachments (
                seq INTEGER NOT NULL REFERENCES messages(seq) ON DELETE CASCADE,
                path TEXT NOT NULL, PRIMARY KEY(seq, path)
            ) WITHOUT ROWID""")
            db.execute("CREATE INDEX IF NOT EXISTS archive_attachment ON attachments(path)")
            yield db

    def append(self, record, paths, limit):
        source = self.source
        with self._connect() as db:
            seq = db.execute("INSERT INTO messages(record_id, account_id, object_key, received_at, payload) VALUES (?, ?, ?, ?, ?)", (
                str(record.get(f"{source}_record_id") or ""),
                str(record.get(f"{source}_account_id") or ""),
                str(record.get(f"{source}_record_object_key") or ""),
                str(record.get("received_at") or ""),
                json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
            )).lastrowid
            db.executemany("INSERT INTO attachments VALUES (?, ?)", ((seq, str(path)) for path in set(paths)))
            return self._prune(db, limit)

    def page(self, account_id, page, page_size, *, object_key="", locate_id=""):
        filters = []
        parameters = []
        if account_id:
            filters.append("account_id=?")
            parameters.append(account_id)
        if object_key:
            filters.append("object_key=?")
            parameters.append(object_key)
        where = f" WHERE {' AND '.join(filters)}" if filters else ""
        with self._connect() as db:
            db.execute("BEGIN")
            total = db.execute(f"SELECT COUNT(*) FROM messages{where}", parameters).fetchone()[0]
            total_pages = max(1, (total + page_size - 1) // page_size) if page_size else 1
            if locate_id and page_size:
                row = db.execute(
                    "SELECT position FROM (SELECT record_id, row_number() OVER (ORDER BY received_at DESC, seq DESC) "
                    f"AS position FROM messages{where}) WHERE record_id=? ORDER BY position LIMIT 1",
                    (*parameters, locate_id),
                ).fetchone()
                if row:
                    page = (row[0] - 1) // page_size + 1
            page = min(page, total_pages)
            rows = db.execute(
                f"SELECT payload FROM messages{where} ORDER BY received_at DESC, seq DESC LIMIT ? OFFSET ?",
                (*parameters, page_size or -1, (page - 1) * page_size),
            ).fetchall()
        return [json.loads(payload) for (payload,) in reversed(rows)], {
            "page": page, "page_size": page_size, "total": total, "total_pages": total_pages,
        }

    def find(self, record_id):
        with self._connect() as db:
            row = db.execute(
                "SELECT payload FROM messages WHERE record_id=? ORDER BY seq LIMIT 1", (record_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def size(self):
        with self._connect() as db:
            if not db.execute("SELECT 1 FROM messages LIMIT 1").fetchone():
                return 0
            page_count = db.execute("PRAGMA page_count").fetchone()[0]
            free_pages = db.execute("PRAGMA freelist_count").fetchone()[0]
            page_size = db.execute("PRAGMA page_size").fetchone()[0]
            return (page_count - free_pages) * page_size

    def count(self):
        with self._connect() as db:
            return self._count(db)

    def delete(self, *, record_id=None, object_key=None, account_id=None):
        conditions = []
        parameters = []
        for name, value in (("record_id", record_id), ("object_key", object_key), ("account_id", account_id)):
            if value is not None:
                conditions.append(f"{name}=?")
                parameters.append(value)
        where = " AND ".join(conditions) or "1"
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            return self._delete(db, f"SELECT seq FROM messages WHERE {where}", parameters)

    def prune(self, limit):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            return self._prune(db, limit)

    def _prune(self, db, limit):
        overflow = self._count(db) - limit
        if overflow <= 0:
            return 0, []
        return self._delete(db, "SELECT seq FROM messages ORDER BY received_at, seq LIMIT ?", (overflow,))

    @staticmethod
    def _count(db):
        return db.execute("SELECT total FROM message_count WHERE id=1").fetchone()[0]

    @staticmethod
    def _delete(db, targets, parameters):
        candidates = {path for (path,) in db.execute(
            f"SELECT path FROM attachments WHERE seq IN ({targets})", parameters
        )}
        count = db.execute(f"DELETE FROM messages WHERE seq IN ({targets})", parameters).rowcount
        unused_paths = [
            path for path in candidates
            if not db.execute("SELECT 1 FROM attachments WHERE path=? LIMIT 1", (path,)).fetchone()
        ]
        return count, unused_paths
