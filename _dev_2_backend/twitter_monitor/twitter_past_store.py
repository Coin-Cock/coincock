"""Publisher archives keyed by immutable author ID."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
import shutil
import sqlite3

from twitter_monitor.twitter_monitor_paths import TWITTER_MONITOR_HOME_DIR


class TwitterPastStore:
    def __init__(self, root):
        self.root = root

    @contextmanager
    def connect(self):
        self.root.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.root / "posts.sqlite3")) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("""
                CREATE TABLE IF NOT EXISTS targets (
                    id INTEGER PRIMARY KEY, author TEXT NOT NULL UNIQUE
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS posts (
                    target INTEGER NOT NULL, post_id TEXT NOT NULL,
                    created_at TEXT NOT NULL, content_type TEXT NOT NULL, text TEXT NOT NULL, media TEXT NOT NULL,
                    PRIMARY KEY (target, post_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS posts_time
                ON posts (target, created_at DESC, length(post_id) DESC, post_id DESC)
            """)
            yield db

    def archive_id(self, author, *, create=True):
        if not create and not (self.root / "posts.sqlite3").is_file():
            return None
        with self.connect() as db:
            if create:
                db.execute("INSERT OR IGNORE INTO targets(author) VALUES (?)", (author,))
            row = db.execute("SELECT id FROM targets WHERE author = ?", (author,)).fetchone()
            return row["id"] if row else None

    def has_posts(self, target_id):
        if target_id is None:
            return False
        with self.connect() as db:
            return db.execute("SELECT 1 FROM posts WHERE target = ? LIMIT 1", (target_id,)).fetchone() is not None

    def delete_posts(self, target_id, *, post_id=None):
        if target_id is None:
            return 0
        directory = self.root / str(target_id)
        with self.connect() as db:
            if post_id is None:
                cursor = db.execute("DELETE FROM posts WHERE target = ?", (target_id,))
            else:
                cursor = db.execute("DELETE FROM posts WHERE target = ? AND post_id = ?", (target_id, post_id))
                directory /= post_id
            if directory.is_dir():
                shutil.rmtree(directory)
            return cursor.rowcount

    def merge(self, target_id, posts):
        inserted = []
        with self.connect() as db:
            for post in posts:
                created = datetime.fromisoformat(post["created_at"].replace("Z", "+00:00"))
                if created.tzinfo is None:
                    raise ValueError("twitter_invalid_time")
                stamp = created.astimezone(timezone.utc).isoformat(timespec="microseconds")
                if db.execute(
                    "INSERT OR IGNORE INTO posts VALUES (?, ?, ?, ?, ?, ?)",
                    (target_id, post["id"], stamp, post["content_type"], post["text"], json.dumps(post["media"])),
                ).rowcount:
                    inserted.append(post)
        return inserted

    def page(self, target_id, page, size, locate_id=""):
        if target_id is None:
            return {"records": [], "page": 1, "pages": 1, "total": 0}
        with self.connect() as db:
            db.execute("BEGIN")
            total = db.execute("SELECT count(*) FROM posts WHERE target = ?", (target_id,)).fetchone()[0]
            pages = max(1, (total + size - 1) // size) if size else 1
            if locate_id and size:
                row = db.execute("""
                    SELECT position FROM (
                        SELECT post_id, row_number() OVER (ORDER BY created_at DESC, length(post_id) DESC, post_id DESC)
                            AS position FROM posts WHERE target = ?
                    ) WHERE post_id = ?
                """, (target_id, locate_id)).fetchone()
                if row:
                    page = (row["position"] - 1) // size + 1
            page = min(page, pages)
            rows = db.execute("""
                SELECT * FROM posts WHERE target = ?
                ORDER BY created_at DESC, length(post_id) DESC, post_id DESC LIMIT ? OFFSET ?
            """, (target_id, size or -1, (page - 1) * size))
            records = []
            for row in rows:
                media = [{"name": item["name"], "kind": item["kind"]} for item in json.loads(row["media"])]
                records.append({**row, "media": media})
        return {"records": records, "page": page, "pages": pages, "total": total}

    def post_text(self, author_id, post_id):
        with self.connect() as db:
            row = db.execute("""
                SELECT posts.text FROM targets
                JOIN posts ON posts.target = targets.id
                WHERE targets.author = ? AND posts.post_id = ?
            """, (author_id, post_id)).fetchone()
        return row["text"] if row else ""

    def attachment(self, target_id, post_id, index):
        with self.connect() as db:
            row = db.execute(
                "SELECT media FROM posts WHERE target = ? AND post_id = ?", (target_id, post_id)
            ).fetchone()
            media = json.loads(row["media"]) if row else []
            if not 0 <= index < len(media):
                raise KeyError("twitter_media_missing")
            return media[index]


twitter_past_store = TwitterPastStore(TWITTER_MONITOR_HOME_DIR / "past_posts" / "cards")
