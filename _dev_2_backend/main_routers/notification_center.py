"""Authenticated read receipts for official notices."""

from contextlib import closing
from pathlib import Path
import sqlite3
from typing import Annotated

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, StrictBool, StringConstraints


router = APIRouter(prefix="/notification-center")
DATABASE = Path(__file__).resolve().parents[1] / "data" / "official_notice_reads.sqlite3"
MAX_READ_NOTICES = 1000
NoticeId = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$")]
CREATE_TABLE = "CREATE TABLE IF NOT EXISTS read_notices (id TEXT PRIMARY KEY NOT NULL) WITHOUT ROWID"
CREATE_ORDER_TABLE = """
    CREATE TABLE IF NOT EXISTS read_notice_order (
        sequence INTEGER PRIMARY KEY,
        id TEXT NOT NULL UNIQUE REFERENCES read_notices(id) ON DELETE CASCADE
    )
"""
CREATE_ORDER_TRIGGER = """
    CREATE TRIGGER IF NOT EXISTS record_notice_read_order
    AFTER INSERT ON read_notices
    BEGIN
        INSERT INTO read_notice_order (id) VALUES (NEW.id);
    END
"""
TRIM_READ_NOTICES = """
    DELETE FROM read_notices WHERE id IN (
        SELECT receipt.id
        FROM read_notices AS receipt
        LEFT JOIN read_notice_order AS marked ON marked.id = receipt.id
        ORDER BY marked.sequence DESC, receipt.id
        LIMIT -1 OFFSET ?
    )
"""


class ReadReceipts(BaseModel):
    ids: list[NoticeId] = Field(min_length=1, max_length=20000)
    read: StrictBool


@router.get("/read-receipts")
def get_read_receipts(response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        if not DATABASE.is_file():
            return {"ids": []}
        with closing(sqlite3.connect(DATABASE)) as connection:
            connection.execute(CREATE_TABLE)
            ids = [row[0] for row in connection.execute("SELECT id FROM read_notices")]
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail={"code": "NOTICE_READ_RECEIPTS_UNAVAILABLE"}) from None
    return {"ids": ids}


@router.put("/read-receipts")
def update_read_receipts(payload: ReadReceipts, response: Response):
    response.headers["Cache-Control"] = "no-store"
    try:
        if not payload.read and not DATABASE.is_file():
            return {"ids": []}
        DATABASE.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(DATABASE)) as connection, connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(CREATE_TABLE)
            connection.execute(CREATE_ORDER_TABLE)
            connection.execute(CREATE_ORDER_TRIGGER)
            statement = (
                "INSERT OR IGNORE INTO read_notices (id) VALUES (?)"
                if payload.read else "DELETE FROM read_notices WHERE id = ?"
            )
            # 批量标记接收从新到旧的公告，倒序写入使最新公告在达到上限时优先留下。
            unique_ids = list(dict.fromkeys(payload.ids))
            ids = reversed(unique_ids[:MAX_READ_NOTICES] if payload.read else unique_ids)
            connection.executemany(statement, ((notice_id,) for notice_id in ids))
            connection.execute(TRIM_READ_NOTICES, (MAX_READ_NOTICES,))
            remaining_ids = [row[0] for row in connection.execute("SELECT id FROM read_notices")]
    except (OSError, sqlite3.Error):
        raise HTTPException(status_code=503, detail={"code": "NOTICE_READ_RECEIPTS_UNAVAILABLE"}) from None
    return {"ids": remaining_ids}
