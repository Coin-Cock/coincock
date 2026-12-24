"""Run authorization maintenance as the backend service account."""

import json
from pathlib import Path
import runpy
import sys
import time

from exchanges.utils import dlog
from main_app.authorization_bundle import AuthorizationEndpoint, read_web_origin
from main_app.authorization_store import get_authorization_store
from main_app.log_text import log_message


def revoke_grants(store, grant_id):
    db = store.db
    with store.transaction():
        if grant_id is None:
            db.execute("DELETE FROM operator_pairing_codes")
        ids = db.execute("SELECT id FROM authorizations ORDER BY id").fetchall() if grant_id is None else (
            db.execute("SELECT id FROM authorizations WHERE id=?", (grant_id,)).fetchall()
        )
        db.execute("CREATE TABLE IF NOT EXISTS revoked_authorizations (token_hash TEXT PRIMARY KEY) WITHOUT ROWID")
        now = int(time.time())
        revoked = []
        for (target,) in ids:
            expired = store._remove_expired_codes(now, target)
            invalidated = db.execute("SELECT COUNT(*) FROM pairing_codes WHERE owner_id=?", (target,)).fetchone()[0]
            db.execute(
                "INSERT INTO revoked_authorizations SELECT token_hash FROM authorizations WHERE id=?",
                (target,),
            )
            db.execute("DELETE FROM authorizations WHERE id=?", (target,))
            revoked.append((target, expired, invalidated))

    for target, expired, invalidated in revoked:
        store._log_expired_codes(expired)
        dlog("AUTH", log_message("authorization.token_revoked", "CLI", target, invalidated))
    return len(revoked)


def main(command, *args):
    store = get_authorization_store()
    if command == "get":
        origin, ca, web_site = args
        endpoint = AuthorizationEndpoint(origin, ca, read_web_origin(web_site))
        result = {**endpoint.pack(store.issue(None)), "web_origin": endpoint.web_origin}
    elif command == "list":
        result = [
            {key: grant[key] for key in ("id", "authorized_at", "alias")}
            for grant in store.list()
        ]
    elif command == "revoke":
        result = revoke_grants(store, int(args[0]))
    elif command == "wipe":
        result = revoke_grants(store, None)
    elif command == "remove_totp":
        clear_two_step = runpy.run_path(str(Path(__file__).with_name("two_step_reset.py")))["clear_two_step"]
        with store.transaction():
            result = clear_two_step(store.db)
    else:
        raise ValueError(command)
    print(json.dumps(result), file=sys.__stdout__)


if __name__ == "__main__":
    main(*sys.argv[1:])
