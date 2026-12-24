"""Stage bounded ledger batches and publish the whole import in one transaction."""

import json
import time
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import BaseModel, Field, model_validator

from main_modules import trading_archive_store as archive
from main_modules.module_profit_loss_ledgers import import_ledger_batches

router = APIRouter(prefix="/account/profit-loss-ledgers/import")
LEASE_SECONDS = 30 * 60
MAX_IMPORT_BYTES = 256 * 1024 * 1024
MAX_OPEN_IMPORTS = 4


class Batch(BaseModel):
    kind: Literal["ledger", "labels", "records"]
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def validate_ledger_metadata(self):
        if self.kind == "ledger" and (len(self.rows) != 1 or {"records", "labels"} & self.rows[0].keys()):
            raise ValueError("LEDGER_IMPORT_INVALID_BATCH")
        return self


class Finish(BaseModel):
    batches: int = Field(gt=0, le=1_000_000)


def error(status, code):
    return HTTPException(status, detail={"code": f"LEDGER_IMPORT_{code}"})


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ledger_imports (
        id TEXT PRIMARY KEY, owner INTEGER NOT NULL, expires REAL NOT NULL,
        next_index INTEGER NOT NULL DEFAULT 0, bytes INTEGER NOT NULL DEFAULT 0, result TEXT
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS ledger_import_batches (
        id TEXT NOT NULL, batch_index INTEGER NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(id, batch_index)
    )""")


def delete_batches(db, import_id):
    db.execute("DELETE FROM ledger_import_batches WHERE id=?", (import_id,))


def get_import(db, import_id, owner, now):
    result = db.execute("SELECT next_index, bytes, result FROM ledger_imports WHERE id=? AND owner=? AND expires>?",
                        (import_id, owner, now)).fetchone()
    if result is None:
        raise error(404, "NOT_FOUND")
    return result


async def require_empty_import_start(request: Request):
    if await request.body():
        raise error(400, "INVALID_START")


@router.post("", dependencies=[Depends(require_empty_import_start)])
def begin_import(request: Request):
    owner = request.state.authorization_id
    now = time.time()
    import_id = uuid4().hex
    with archive.transaction() as db:
        setup(db)
        db.execute("DELETE FROM ledger_import_batches WHERE id IN (SELECT id FROM ledger_imports WHERE expires<=?)", (now,))
        db.execute("DELETE FROM ledger_imports WHERE expires<=?", (now,))
        pending = db.execute("SELECT COUNT(*) FROM ledger_imports WHERE owner=? AND result IS NULL", (owner,)).fetchone()[0]
        if pending >= MAX_OPEN_IMPORTS:
            raise error(409, "TOO_MANY_PENDING")
        db.execute("INSERT INTO ledger_imports(id, owner, expires) VALUES (?, ?, ?)", (import_id, owner, now + LEASE_SECONDS))
    return {"import_id": import_id}


@router.put("/{import_id}/batches/{index}")
def upload_batch(import_id: UUID, index: Annotated[int, Path(ge=0, lt=1_000_000)], payload: Batch, request: Request):
    import_key = import_id.hex
    now = time.time()
    try:
        encoded = json.dumps(payload.model_dump(), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        size = len(encoded.encode("utf-8"))
    except (ValueError, UnicodeError) as exc:
        raise error(400, "INVALID_BATCH") from exc

    with archive.transaction() as db:
        setup(db)
        next_index, total, result = get_import(db, import_key, request.state.authorization_id, now)
        if result is not None or index > next_index:
            raise error(409, "UNEXPECTED_BATCH")
        if index < next_index:
            existing = db.execute("SELECT payload FROM ledger_import_batches WHERE id=? AND batch_index=?",
                                  (import_key, index)).fetchone()
            if existing != (encoded,):
                raise error(409, "UNEXPECTED_BATCH")
            return {"next_index": next_index}
        if total + size > MAX_IMPORT_BYTES:
            raise error(413, "TOO_LARGE")
        db.execute("INSERT INTO ledger_import_batches VALUES (?, ?, ?)", (import_key, index, encoded))
        db.execute("UPDATE ledger_imports SET next_index=?, bytes=?, expires=? WHERE id=?",
                   (index + 1, total + size, now + LEASE_SECONDS, import_key))
    return {"next_index": index + 1}


def iter_batches(db, import_id):
    for (encoded,) in db.execute("SELECT payload FROM ledger_import_batches WHERE id=? ORDER BY batch_index", (import_id,)):
        batch = json.loads(encoded)
        yield batch["kind"], batch["rows"]


@router.post("/{import_id}/commit")
def commit_import(import_id: UUID, payload: Finish, request: Request):
    import_key = import_id.hex
    now = time.time()
    with archive.transaction() as db:
        setup(db)
        next_index, _, result = get_import(db, import_key, request.state.authorization_id, now)
        if next_index != payload.batches:
            raise error(409, "INCOMPLETE")
        if result is not None:
            return json.loads(result)
        try:
            result = import_ledger_batches(iter_batches(db, import_key))
        except ValueError as exc:
            raise HTTPException(400, detail=str(exc)) from exc
        db.execute("UPDATE ledger_imports SET result=?, expires=? WHERE id=?",
                   (json.dumps(result), now + LEASE_SECONDS, import_key))
        delete_batches(db, import_key)
    return result


@router.delete("/{import_id}", status_code=204)
def cancel_import(import_id: UUID, request: Request):
    import_key = import_id.hex
    with archive.transaction() as db:
        setup(db)
        deleted = db.execute("DELETE FROM ledger_imports WHERE id=? AND owner=? AND result IS NULL",
                             (import_key, request.state.authorization_id)).rowcount
        if deleted:
            delete_batches(db, import_key)
