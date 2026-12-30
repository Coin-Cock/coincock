"""X full-archive search. One confirmed page at a time, with local deduplication."""

import asyncio
from datetime import datetime, timezone
import json
import re
from time import monotonic

import aiohttp

from twitter_monitor.twitter_monitor_activity_posts import activity_reposted_post
from twitter_monitor.twitter_monitor_service import (
    TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL,
    _twitter_monitor_content_mode_rule,
    _twitter_monitor_content_type,
    _twitter_monitor_extract_media_items,
    _twitter_monitor_rest_error_detail,
    twitter_monitor_service,
)
from twitter_monitor.twitter_monitor_store import twitter_monitor_store
from twitter_monitor.twitter_past_media import twitter_past_media
from twitter_monitor.twitter_past_store import twitter_past_store


_busy = {}
_last_search = {}


def twitter_past_account(account_id):
    account = twitter_monitor_store.get_twitter_account(account_id)
    if not account or not account["enabled"]:
        raise KeyError("twitter_account_not_found")
    return account


def twitter_past_publisher(card_id):
    card = twitter_monitor_store.get_twitter_monitor_card(card_id)
    if not card or not card["twitter_user_id"] or not card["twitter_username"]:
        raise KeyError("twitter_card_not_found")
    return card


def resolve_start(card, request):
    if request.start_time:
        return request.start_time
    if not card.get("twitter_user_created_at"):
        raise ValueError("twitter_creation_missing")
    return datetime.fromisoformat(card["twitter_user_created_at"].replace("Z", "+00:00"))


async def search_page(account_id, token, params):
    delay = _last_search.get(account_id, 0) + 1.05 - monotonic()
    if delay > 0:
        await asyncio.sleep(delay)
    _last_search[account_id] = monotonic()
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=35)) as session:
        async with session.get(
            "https://api.x.com/2/tweets/search/all", params=params, allow_redirects=False,
            headers={"Authorization": f"Bearer {token}"},
        ) as response:
            body = await response.text()
            if response.status != 200:
                detail = _twitter_monitor_rest_error_detail(response.status, body)
                if detail == TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL:
                    error = RuntimeError(detail)
                    error.status_code = response.status
                    error.response_body = body
                    await twitter_monitor_service._pause_twitter_account_tasks_for_credit_insufficient(
                        account_id, "twitter_past_search", error, True,
                    )
                raise ValueError(detail)
            return json.loads(body)


def normalize_post(payload, post):
    post_id = post["id"]
    if not re.fullmatch(r"[0-9]{1,19}", post_id):
        raise ValueError("twitter_invalid_post")
    original = activity_reposted_post(payload, post)
    body = original or post
    text = (body.get("note_tweet") or {}).get("text") or body.get("text", "")
    items = _twitter_monitor_extract_media_items(payload, post, body)
    media = twitter_past_media(items)
    if media:
        for link in (body.get("entities") or {}).get("urls", []):
            if link.get("media_key") and link.get("url"):
                text = text.replace(link["url"], "")
    return {
        "id": post_id, "text": text.strip(), "created_at": post["created_at"],
        "content_type": _twitter_monitor_content_type(post), "media": media,
    }


def ensure_twitter_past_author_idle(author):
    if author in _busy.values():
        raise ValueError("twitter_search_busy")


async def fetch_twitter_past_page(account_id, card_id, request):
    if account_id in _busy:
        raise ValueError("twitter_search_busy")
    card = twitter_past_publisher(card_id)
    author = card["twitter_user_id"]
    _busy[account_id] = author
    try:
        account = twitter_past_account(account_id)
        token = twitter_monitor_store.get_twitter_account_bearer_token(account)
        if not token:
            raise ValueError("twitter_account_bearer_token_required")
        if author != request.expected_author or card["twitter_username"] != request.expected_username:
            raise ValueError("twitter_author_changed")
        start = resolve_start(card, request)
        if start >= datetime.now(timezone.utc):
            raise ValueError("twitter_invalid_time")
        mode_rule = _twitter_monitor_content_mode_rule(request.modes)
        params = {
            "query": f"from:{card['twitter_username']} {mode_rule}".strip(),
            "sort_order": "recency",
            "start_time": start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "max_results": request.count,
            "tweet.fields": "id,created_at,author_id,text,note_tweet,attachments,entities,referenced_tweets,in_reply_to_user_id",
            "expansions": "attachments.media_keys",
            "media.fields": "media_key,type,url,variants",
        }
        if request.until_id:
            params["until_id"] = request.until_id
        if request.next_token:
            params["next_token"] = request.next_token
        result = await search_page(account_id, token, params)
        raw_posts = result.get("data", [])
        meta = result.get("meta")
        if not isinstance(meta, dict) or not isinstance(raw_posts, list) or meta.get("result_count") != len(raw_posts):
            raise ValueError("twitter_invalid_page")
        posts = []
        for post in raw_posts:
            if post.get("author_id") != author:
                raise ValueError("twitter_author_changed")
            posts.append(normalize_post(result, post))
        target_id = twitter_past_store.archive_id(author)
        inserted = twitter_past_store.merge(target_id, posts) if posts else []
        return {
            "received": len(posts), "added": len(inserted), "next_token": meta.get("next_token"),
            "start_time": params["start_time"], "partial": bool(result.get("errors")),
        }, inserted, target_id
    finally:
        del _busy[account_id]
