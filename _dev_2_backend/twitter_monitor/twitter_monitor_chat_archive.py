"""Indexed access to published X posts in the monitor archive."""

import json

from main_modules.monitor_archive_store import MonitorArchive


class TwitterMonitorChatArchive(MonitorArchive):
    def attach_media(self, record_id, items, paths, unavailable):
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT seq, payload FROM messages WHERE record_id=?", (record_id,)).fetchone()
            if not row:
                return False
            seq, payload = row
            record = json.loads(payload)
            record.update(twitter_media_items=items, twitter_image_unavailable=unavailable)
            db.execute("UPDATE messages SET payload=? WHERE seq=?",
                       (json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False), seq))
            db.executemany("INSERT INTO attachments VALUES (?, ?)", ((seq, str(path)) for path in set(paths)))
            return True

    def published_post_text(self, post_id):
        with self._connect() as db:
            db.execute("""
                CREATE INDEX IF NOT EXISTS twitter_published_post_id
                ON messages(json_extract(payload, '$.twitter_post_id'), seq DESC)
                WHERE json_extract(payload, '$.twitter_activity_event_type') = 'post.create'
            """)
            row = db.execute("""
                SELECT json_extract(payload, '$.twitter_post_text')
                FROM messages
                WHERE json_extract(payload, '$.twitter_activity_event_type') = 'post.create'
                  AND json_extract(payload, '$.twitter_post_id') = ?
                  AND trim(coalesce(json_extract(payload, '$.twitter_post_text'), '')) <> ''
                ORDER BY seq DESC
                LIMIT 1
            """, (post_id,)).fetchone()
        return row[0] if row else ""
