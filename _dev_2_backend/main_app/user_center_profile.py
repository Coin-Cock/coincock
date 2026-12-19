"""The shared user center profile of this backend instance."""

import base64
import hashlib
import secrets
import string
from functools import lru_cache
from io import BytesIO

from PIL import Image

from main_app.authorization_store import get_authorization_store


AVATAR_SIZE = 128
MAX_AVATAR_BYTES = 96 * 1024


def normalize_avatar(png):
    with Image.open(BytesIO(png), formats=["PNG"]) as source:
        if source.size != (AVATAR_SIZE, AVATAR_SIZE) or source.get_format_mimetype() != "image/png":
            raise ValueError("AUTH_PROFILE_AVATAR_INVALID")
        source.verify()
    with Image.open(BytesIO(png), formats=["PNG"]) as source:
        avatar = source.convert("RGBA")
        avatar.info.clear()
        result = BytesIO()
        avatar.save(result, format="PNG")
        return result.getvalue()


class UserCenterProfile:
    def __init__(self, authorization):
        self.authorization = authorization
        self.db = authorization.db
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS user_center_profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                nickname TEXT NOT NULL,
                avatar_id TEXT,
                avatar_png BLOB
            )
        """)
        suffix = "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(6))
        self.db.execute("""
            INSERT INTO user_center_profile (id, nickname) VALUES (1, ?)
            ON CONFLICT(id) DO NOTHING
        """, (f"coincock_{suffix}",))

    def read(self, known_avatar_id):
        row = self.db.execute("""
            SELECT nickname, avatar_id,
                   CASE WHEN avatar_id IS NOT ? THEN avatar_png END AS avatar_png
            FROM user_center_profile WHERE id=1
        """, (known_avatar_id,)).fetchone()
        png = row["avatar_png"]
        return {
            "nickname": row["nickname"],
            "avatar_id": row["avatar_id"],
            "avatar_png": base64.b64encode(png).decode("ascii") if png is not None else None,
        }

    def rename(self, owner_id, nickname):
        with self.authorization.transaction():
            self.authorization.require_owner(owner_id)
            return bool(self.db.execute("""
                UPDATE user_center_profile SET nickname=? WHERE id=1 AND nickname IS NOT ?
            """, (nickname, nickname)).rowcount)

    def replace_avatar(self, owner_id, png):
        avatar_id = hashlib.sha256(png).hexdigest()
        with self.authorization.transaction():
            self.authorization.require_owner(owner_id)
            changed = self.db.execute("""
                UPDATE user_center_profile SET avatar_id=?, avatar_png=?
                WHERE id=1 AND avatar_id IS NOT ?
            """, (avatar_id, png, avatar_id)).rowcount
        return avatar_id, bool(changed)

    def remove_avatar(self, owner_id):
        with self.authorization.transaction():
            self.authorization.require_owner(owner_id)
            return bool(self.db.execute("""
                UPDATE user_center_profile SET avatar_id=NULL, avatar_png=NULL
                WHERE id=1 AND avatar_id IS NOT NULL
            """).rowcount)


@lru_cache(maxsize=1)
def get_user_center_profile():
    return UserCenterProfile(get_authorization_store())
