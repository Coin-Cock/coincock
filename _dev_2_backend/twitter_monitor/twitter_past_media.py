"""Store X attachment links with posts and cache their files separately from live activity."""

import asyncio
from pathlib import Path
import re
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import aiohttp

from twitter_monitor.twitter_past_store import twitter_past_store


_DOWNLOADS = asyncio.Semaphore(4)
_FORMATS = {
    "jpg": "image", "jpeg": "image", "png": "image", "webp": "image", "gif": "image",
    "mp4": "video", "webm": "video", "mov": "video",
    "mp3": "audio", "m4a": "audio", "wav": "audio", "ogg": "audio", "aac": "audio",
}


def twitter_past_media(items):
    media = []
    for item in items:
        url = item["media_url"]
        if not url.startswith(("https://pbs.twimg.com/", "https://video.twimg.com/")):
            continue
        parsed = urlsplit(url)
        path = Path(parsed.path)
        extension = parse_qs(parsed.query).get("format", [path.suffix.lstrip(".")])[0].lower()
        if extension not in _FORMATS:
            extension = {"photo": "jpg", "audio": "mp3", "video": "mp4",
                         "animated_gif": "mp4"}.get(item["media_type"], "bin")
        stem = re.sub(r"[^a-zA-Z0-9_-]", "_", path.stem)[:100] or "media"
        media.append({
            "url": url, "name": f"{stem}.{extension}", "kind": _FORMATS.get(extension, "file"),
        })
    return media


async def cache_twitter_past_media(session, target_id, post_id, index, item):
    directory = twitter_past_store.root / str(target_id) / post_id
    destination = directory / str(index)
    async with _DOWNLOADS:
        try:
            if twitter_past_store.attachment(target_id, post_id, index) != item:
                raise ValueError("twitter_media_unavailable")
        except KeyError:
            raise ValueError("twitter_media_unavailable") from None
        if destination.is_file():
            return destination
        temporary = twitter_past_store.root / uuid4().hex
        try:
            async with session.get(item["url"], allow_redirects=False, timeout=90) as response:
                if response.status != 200 or response.content_type.startswith("text/"):
                    raise ValueError("twitter_media_unavailable")
                with temporary.open("wb") as output:
                    async for chunk in response.content.iter_chunked(256 * 1024):
                        output.write(chunk)
                try:
                    if twitter_past_store.attachment(target_id, post_id, index) != item:
                        raise ValueError("twitter_media_unavailable")
                except KeyError:
                    raise ValueError("twitter_media_unavailable") from None
                if not temporary.stat().st_size:
                    raise ValueError("twitter_media_unavailable")
                directory.mkdir(parents=True, exist_ok=True)
                temporary.replace(destination)
                return destination
        finally:
            temporary.unlink(missing_ok=True)


async def cache_twitter_past_page(posts, target_id):
    pending = [(post["id"], index, item) for post in posts for index, item in enumerate(post["media"])]
    if not pending:
        return 0
    async with aiohttp.ClientSession() as session:
        results = await asyncio.gather(*(
            cache_twitter_past_media(session, target_id, post_id, index, item)
            for post_id, index, item in pending
        ), return_exceptions=True)
    return sum(isinstance(result, Exception) for result in results)
