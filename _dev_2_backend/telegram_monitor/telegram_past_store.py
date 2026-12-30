"""Telegram history is independent of live chat retention."""
from contextlib import closing
import sqlite3


class TelegramPastStore:
    def __init__(self, directory):
        self.directory = directory

    def connect(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.directory / "messages.sqlite3")
        db.row_factory = sqlite3.Row
        db.execute("""CREATE TABLE IF NOT EXISTS history (
            publisher TEXT NOT NULL, chat_id INTEGER NOT NULL, topic_id INTEGER,
            message_id INTEGER NOT NULL, text TEXT NOT NULL, venue TEXT NOT NULL,
            created_at TEXT NOT NULL, PRIMARY KEY(publisher, chat_id, message_id)
        )""")
        db.execute("""CREATE INDEX IF NOT EXISTS history_time
            ON history(publisher, created_at DESC, message_id DESC, chat_id DESC)""")
        return db

    def save(self, rows):
        with closing(self.connect()) as db, db:
            return db.executemany("""INSERT INTO history VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(publisher,chat_id,message_id) DO NOTHING""", rows).rowcount

    def message_text(self, publisher, record_id):
        chat_id, _, message_id = record_id.partition("/")
        with closing(self.connect()) as db:
            row = db.execute("SELECT text FROM history WHERE publisher=? AND chat_id=? AND message_id=?",
                             (publisher, chat_id, message_id)).fetchone()
            return row["text"] if row else ""

    def page(self, publisher, page, size, locate_id=""):
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            total = db.execute("SELECT count(*) FROM history WHERE publisher=?", (publisher,)).fetchone()[0]
            pages = max(1, (total + size - 1) // size) if size else 1
            if locate_id and size:
                chat_id, _, message_id = locate_id.partition("/")
                row = db.execute("""
                    SELECT position FROM (
                        SELECT chat_id, message_id, row_number() OVER (ORDER BY created_at DESC, message_id DESC, chat_id DESC)
                            AS position FROM history WHERE publisher = ?
                    ) WHERE chat_id = ? AND message_id = ?
                """, (publisher, chat_id, message_id)).fetchone()
                if row:
                    page = (row["position"] - 1) // size + 1
            page = min(page, pages)
            rows = db.execute("""SELECT chat_id,topic_id,message_id,text,venue,created_at
                FROM history WHERE publisher=? ORDER BY created_at DESC,message_id DESC,chat_id DESC
                LIMIT ? OFFSET ?""", (publisher, size or -1, (page - 1) * size))
            return dict(records=[dict(row) for row in rows], pages=pages, page=page, total=total)

    def delete(self, publisher, chat_id=None, message_id=None):
        with closing(self.connect()) as db, db:
            if chat_id is None:
                return db.execute("DELETE FROM history WHERE publisher=?", (publisher,)).rowcount
            return db.execute("DELETE FROM history WHERE publisher=? AND chat_id=? AND message_id=?",
                              (publisher, chat_id, message_id)).rowcount
