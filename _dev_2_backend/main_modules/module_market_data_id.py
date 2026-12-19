"""订阅与市场规则共用的持久化短 ID 注册表。"""

import os
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from main_modules.module_id_pool import IdPool


ID_BODY_LENGTH = 4
ID_SUFFIXES = {"feed": "f", "rule": "r"}
STORAGE_FILE = Path(
    os.environ.get(
        "TRADING_MARKET_DATA_IDS_DB_PATH",
        Path(__file__).resolve().parents[1] / "data" / "typed_market_data_ids.sqlite3",
    )
)


class MarketDataIdRegistry:
    def __init__(self, path=STORAGE_FILE):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.ids = {}
        self.pools = None

    def _initialize(self, db):
        db.execute(
            "CREATE TABLE IF NOT EXISTS market_data_ids "
            "(owner TEXT PRIMARY KEY NOT NULL, short_id TEXT UNIQUE NOT NULL)"
        )
        rows = dict(db.execute("SELECT owner, short_id FROM market_data_ids"))
        self.pools = {
            kind: IdPool("market_" + kind, length=ID_BODY_LENGTH, suffix=suffix, occupied=rows.values())
            for kind, suffix in ID_SUFFIXES.items()
        }
        self.ids.update(rows)

    def allocate(self, kind, key):
        suffix = ID_SUFFIXES[kind]
        owner = f"{kind}:{ID_BODY_LENGTH}:{suffix}:{key}"
        with self.lock:
            if owner in self.ids:
                return self.ids[owner]
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path)) as db:
                if self.pools is None:
                    self._initialize(db)
                db.execute("BEGIN IMMEDIATE")
                with db:
                    row = db.execute(
                        "SELECT short_id FROM market_data_ids WHERE owner = ?", (owner,)
                    ).fetchone()
                    if row is None:
                        pool = self.pools[kind]
                        while True:
                            short_id = pool.take()
                            try:
                                inserted = db.execute(
                                    "INSERT INTO market_data_ids VALUES (?, ?) "
                                    "ON CONFLICT(short_id) DO NOTHING",
                                    (owner, short_id),
                                )
                                if inserted.rowcount:
                                    break
                            except sqlite3.Error:
                                pool.release(short_id)
                                raise
                    else:
                        short_id = row[0]
            self.ids[owner] = short_id
            return short_id


market_data_ids = MarketDataIdRegistry()
