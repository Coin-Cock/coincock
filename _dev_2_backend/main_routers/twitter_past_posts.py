"""Publisher cards, paid archive queries and local history browsing."""

from typing import Literal

import aiohttp
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import AwareDatetime, BaseModel, Field


router = APIRouter(prefix="/twitter-monitor/past-posts")


class TwitterPastRequest(BaseModel):
    twitter_account_id: str = Field(min_length=1)
    count: int = Field(ge=10, le=500, strict=True)
    modes: list[Literal["post", "reply", "quote", "retweet"]] = Field(min_length=1, max_length=4)
    until_id: str | None = Field(default=None, pattern=r"^[1-9][0-9]{0,18}$")
    start_time: AwareDatetime | None = None
    expected_username: str = Field(pattern=r"^[A-Za-z0-9_]{1,15}$")
    expected_author: str = Field(pattern=r"^[1-9][0-9]{0,19}$")
    next_token: str | None = Field(default=None, min_length=1)


def publisher_author(card_id):
    from twitter_monitor.twitter_past_search import twitter_past_publisher

    try:
        return twitter_past_publisher(card_id)["twitter_user_id"]
    except KeyError as exc:
        raise HTTPException(404, detail=exc.args[0]) from exc


@router.get("/{card_id}")
def list_twitter_past_posts(
    card_id: str, page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=0, le=100000),
    locate_id: str = Query("", max_length=250),
):
    from twitter_monitor.twitter_past_store import twitter_past_store

    target_id = twitter_past_store.archive_id(publisher_author(card_id), create=False)
    return twitter_past_store.page(target_id, page, page_size, locate_id)


@router.delete("/{card_id}")
@router.delete("/{card_id}/{post_id}")
async def delete_twitter_past_posts(card_id: str, post_id: str | None = None):
    from twitter_monitor.twitter_past_search import ensure_twitter_past_author_idle
    from twitter_monitor.twitter_past_store import twitter_past_store

    if post_id is not None and (not post_id.isascii() or not post_id.isdecimal() or len(post_id) > 19):
        raise HTTPException(422, detail="twitter_invalid_post")
    author = publisher_author(card_id)
    try:
        ensure_twitter_past_author_idle(author)
    except ValueError as exc:
        raise HTTPException(409, detail=str(exc)) from exc
    target_id = twitter_past_store.archive_id(author, create=False)
    return {"deleted": twitter_past_store.delete_posts(target_id, post_id=post_id)}


@router.post("/{card_id}/fetch")
async def fetch_twitter_past_posts(
    card_id: str, payload: TwitterPastRequest, background: BackgroundTasks,
):
    from twitter_monitor.twitter_past_search import fetch_twitter_past_page
    from twitter_monitor.twitter_past_media import cache_twitter_past_page

    try:
        result, posts, target_id = await fetch_twitter_past_page(payload.twitter_account_id, card_id, payload)
    except KeyError as exc:
        if exc.args[0] in ("twitter_account_not_found", "twitter_card_not_found"):
            raise HTTPException(404, detail=exc.args[0]) from exc
        raise HTTPException(502, detail="twitter_search_failed") from exc
    except (TimeoutError, aiohttp.ClientError, TypeError) as exc:
        raise HTTPException(502, detail="twitter_search_failed") from exc
    except ValueError as exc:
        code = str(exc)
        raise HTTPException(400, detail=code if code.startswith("twitter_") else "twitter_search_failed") from exc
    background.add_task(cache_twitter_past_page, posts, target_id)
    return result


@router.get("/{card_id}/{post_id}/media/{index}")
async def get_twitter_past_media(card_id: str, post_id: str, index: int):
    from twitter_monitor.twitter_past_media import cache_twitter_past_media

    from twitter_monitor.twitter_past_store import twitter_past_store

    target_id = twitter_past_store.archive_id(publisher_author(card_id), create=False)
    try:
        item = twitter_past_store.attachment(target_id, post_id, index)
        async with aiohttp.ClientSession() as session:
            path = await cache_twitter_past_media(session, target_id, post_id, index, item)
    except KeyError as exc:
        raise HTTPException(404, detail=exc.args[0]) from exc
    except (OSError, aiohttp.ClientError, ValueError) as exc:
        raise HTTPException(502, detail="twitter_media_unavailable") from exc
    return FileResponse(path, filename=item["name"], media_type="application/octet-stream",
                        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})
