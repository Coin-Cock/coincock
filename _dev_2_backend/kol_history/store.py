import json
import sqlite3
from contextlib import contextmanager
from decimal import localcontext
from pathlib import Path

from main_modules.module_id_pool import IdPool


class KolHistoryStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS profiles (
                    id TEXT PRIMARY KEY, alias TEXT NOT NULL DEFAULT '',
                    bio TEXT NOT NULL DEFAULT '', avatar BLOB
                );
                CREATE TABLE IF NOT EXISTS excluded_stats (
                    kol_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    scope TEXT NOT NULL CHECK(scope IN ('closed', 'unclosed')),
                    PRIMARY KEY (kol_id, scope)
                );
                CREATE TABLE IF NOT EXISTS bindings (
                    platform TEXT NOT NULL, card_id TEXT NOT NULL,
                    kol_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    PRIMARY KEY (platform, card_id)
                );
                CREATE TABLE IF NOT EXISTS calls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, kol_id TEXT NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
                    called_at TEXT NOT NULL, payload TEXT NOT NULL,
                    price TEXT, price_provider TEXT, price_state TEXT NOT NULL DEFAULT 'pending'
                );
                CREATE INDEX IF NOT EXISTS calls_profile_time ON calls(kol_id, called_at DESC, id DESC);
                CREATE INDEX IF NOT EXISTS calls_pending_time ON calls(called_at) WHERE price_state = 'pending';
            """)
            self.ids = IdPool("kol", suffix="k", occupied=[row["id"] for row in db.execute("SELECT id FROM profiles")])

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def profiles(self):
        with self.connect() as db:
            return {
                "profiles": [dict(row) for row in db.execute(
                    "SELECT id, alias, bio, avatar IS NOT NULL AS has_avatar FROM profiles ORDER BY rowid"
                )],
                "bindings": [dict(row) for row in db.execute("SELECT * FROM bindings ORDER BY rowid")],
            }

    def create_profile(self):
        kol_id = self.ids.take()
        try:
            with self.connect() as db:
                db.execute("INSERT INTO profiles(id) VALUES (?)", (kol_id,))
        except sqlite3.Error:
            self.ids.release(kol_id)
            raise
        return kol_id

    def alias(self, kol_id):
        with self.connect() as db:
            row = db.execute("SELECT alias FROM profiles WHERE id = ?", (kol_id,)).fetchone()
            return row["alias"] if row else ""

    def update_profile(self, kol_id, fields):
        with self.connect() as db:
            sql = {
                "alias": "UPDATE profiles SET alias = ? WHERE id = ?",
                "bio": "UPDATE profiles SET bio = ? WHERE id = ?",
                "avatar": "UPDATE profiles SET avatar = ? WHERE id = ?",
            }
            for key, value in fields.items():
                if not db.execute(sql[key], (value, kol_id)).rowcount:
                    raise KeyError(kol_id)

    def delete_profile(self, kol_id):
        with self.connect() as db:
            row = db.execute("DELETE FROM profiles WHERE id = ? RETURNING alias", (kol_id,)).fetchone()
            if not row:
                raise KeyError(kol_id)
            return row["alias"]

    def avatar(self, kol_id):
        with self.connect() as db:
            row = db.execute("SELECT avatar FROM profiles WHERE id = ?", (kol_id,)).fetchone()
            return row["avatar"] if row else None

    def bind(self, kol_id, platform, card_id):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM profiles WHERE id = ?", (kol_id,)).fetchone():
                raise KeyError(kol_id)
            db.execute("INSERT INTO bindings VALUES (?, ?, ?)", (platform, card_id, kol_id))

    def unbind(self, kol_id, platform, card_id):
        with self.connect() as db:
            db.execute("DELETE FROM bindings WHERE kol_id = ? AND platform = ? AND card_id = ?",
                       (kol_id, platform, card_id))

    def add_call(self, kol_id, payload):
        source = payload.get("source")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM profiles WHERE id = ?", (kol_id,)).fetchone():
                raise KeyError(kol_id)
            if source and not db.execute(
                "SELECT 1 FROM bindings WHERE kol_id = ? AND platform = ? AND card_id = ?",
                (kol_id, source["platform"], source["card_id"]),
            ).fetchone():
                raise ValueError("source_unbound")
            return db.execute("INSERT INTO calls(kol_id, called_at, payload) VALUES (?, ?, ?)",
                              (kol_id, payload["called_at"], json.dumps(payload, ensure_ascii=False))).lastrowid

    def stats_scope(self, kol_id, scope=None, enabled=None):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE" if scope else "BEGIN")
            if not db.execute("SELECT 1 FROM profiles WHERE id = ?", (kol_id,)).fetchone():
                raise KeyError(kol_id)
            if scope:
                if enabled:
                    db.execute("DELETE FROM excluded_stats WHERE kol_id = ? AND scope = ?", (kol_id, scope))
                else:
                    db.execute("INSERT OR IGNORE INTO excluded_stats VALUES (?, ?)", (kol_id, scope))
            excluded = {row[0] for row in db.execute("SELECT scope FROM excluded_stats WHERE kol_id = ?", (kol_id,))}
            return {key: key not in excluded for key in ("closed", "unclosed")}

    def calls(self, kol_id, page, page_size, locate_id=None):
        with self.connect() as db:
            db.execute("BEGIN")
            total = db.execute("SELECT COUNT(*) FROM calls WHERE kol_id = ?", (kol_id,)).fetchone()[0]
            size = page_size or max(1, total)
            pages = max(1, (total + size - 1) // size)
            if locate_id is not None:
                row = db.execute(
                    "SELECT position FROM (SELECT id, row_number() OVER (ORDER BY called_at DESC, id DESC) "
                    "AS position FROM calls WHERE kol_id = ?) WHERE id = ?", (kol_id, locate_id),
                ).fetchone()
                if row:
                    page = (row["position"] - 1) // size + 1
            page = min(page, pages)
            rows = db.execute(
                "SELECT id, payload, price, price_provider, price_state FROM calls WHERE kol_id = ? "
                "ORDER BY called_at DESC, id DESC LIMIT ? OFFSET ?",
                (kol_id, size, (page - 1) * size),
            )
            return {"page": page, "pages": pages, "records": [
                {**json.loads(row["payload"]), "id": row["id"], "price": row["price"], "price_provider": row["price_provider"],
                 "price_state": row["price_state"]} for row in rows
            ]}

    def calls_for_latest_prices(self, kol_id, call_ids):
        placeholders = ", ".join("?" for _ in call_ids)
        with self.connect() as db:
            rows = db.execute(
                "SELECT id, payload, price_provider FROM calls WHERE kol_id = ? "
                f"AND id IN ({placeholders})",
                (kol_id, *call_ids),
            )
            return [(row["id"], json.loads(row["payload"]), row["price_provider"]) for row in rows]

    def delete_calls(self, kol_id, call_id=None):
        query = "DELETE FROM calls WHERE kol_id = ?"
        params = (kol_id,)
        if call_id is not None:
            query += " AND id = ?"
            params += (call_id,)
        with self.connect() as db:
            return [row["id"] for row in db.execute(query + " RETURNING id", params)]

    def pending(self, cutoff):
        with self.connect() as db:
            return [(row["id"], row["kol_id"], json.loads(row["payload"])) for row in db.execute(
                "SELECT id, kol_id, payload FROM calls WHERE price_state = 'pending' AND called_at < ? ORDER BY id LIMIT 12",
                (cutoff,),
            )]

    def settle_price(self, call_id, price, provider):
        with self.connect() as db:
            state = "ready" if price is not None else "unavailable"
            return bool(db.execute("UPDATE calls SET price = ?, price_provider = ?, price_state = ? "
                                   "WHERE id = ? AND price_state = 'pending'",
                                   (price, provider, state, call_id)).rowcount)

    def set_manual_price(self, kol_id, call_id, expected_state, expected_price, entered_price):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT payload, price_state, price FROM calls WHERE kol_id = ? AND id = ?", (kol_id, call_id),
            ).fetchone()
            if not row:
                raise KeyError(call_id)
            if row["price_state"] != expected_state or row["price"] != expected_price:
                raise ValueError("price_changed")
            is_prediction = json.loads(row["payload"])["market"] == "PM"
            if is_prediction:
                if not 0 <= entered_price <= 100:
                    raise ValueError("price_invalid")
                with localcontext() as context:
                    context.prec = 40
                    entered_price /= 100
            elif entered_price <= 0:
                raise ValueError("price_invalid")
            price = format(entered_price, "f")
            if "." in price:
                price = price.rstrip("0").rstrip(".")
            db.execute("UPDATE calls SET price = ?, price_provider = NULL, price_state = 'manual' WHERE id = ?",
                       (price, call_id))
            return {"price": price, "price_state": "manual", "price_provider": None}, is_prediction
