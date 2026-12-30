"""Normalize and match filters for X Activity post.create deliveries."""

import re


POST_TYPES = ("post", "reply", "quote", "retweet")
IDENTITY_TYPES = frozenset(("username", "user_id", "display_name"))
REFERENCE_TYPES = {"reply": "replied_to", "quote": "quoted", "retweet": "retweeted"}
RETWEET_PREFIX = re.compile(r"^RT\s+@[A-Za-z0-9_]+:\s*")
POST_URL = re.compile(r"^https?://(?:www\.)?(?:x|twitter)\.com/[^/?#]+/status/([0-9]+)(?:[/?#]|$)", re.I)


def normalize_post_filter(value):
    source = value if isinstance(value, dict) else {}
    post_type = str(source.get("post_type", "all")).strip()
    identity_type = str(source.get("identity_type", "username")).strip()
    identity_value = str(source.get("identity_value") or "").strip()
    selected = set(post_type.split(","))
    if (selected != {"all"} and not selected.issubset(POST_TYPES)) or identity_type not in IDENTITY_TYPES:
        raise ValueError("twitter_monitor_activity_post_filter_invalid")
    if selected == set(POST_TYPES):
        selected = {"all"}
    post_type = "all" if selected == {"all"} else ",".join(kind for kind in POST_TYPES if kind in selected)
    if post_type == "post":
        identity_value = ""
    if identity_type == "username":
        if identity_value == "@":
            raise ValueError("twitter_monitor_activity_post_identity_invalid")
        identity_value = identity_value.removeprefix("@")
        valid = not identity_value or bool(re.fullmatch(r"[A-Za-z0-9_]{1,15}", identity_value))
    elif identity_type == "user_id":
        valid = not identity_value or bool(re.fullmatch(r"[0-9]{1,19}", identity_value))
    else:
        valid = len(identity_value) <= 50
    if not valid:
        raise ValueError("twitter_monitor_activity_post_identity_invalid")
    return {"post_type": post_type, "identity_type": identity_type, "identity_value": identity_value}


def _references(post, reference_type):
    return [
        str(item["id"]) for item in post.get("referenced_tweets") or []
        if isinstance(item, dict) and item.get("type") == reference_type and item.get("id")
    ]


def _included_objects(activity, kind):
    objects = {}
    includes = activity.get("includes")
    if not isinstance(includes, dict):
        return objects
    for item in includes.get(kind) or []:
        if not isinstance(item, dict):
            continue
        item = item.get("data", item)
        if isinstance(item, dict) and item.get("id"):
            objects[str(item["id"])] = item
    return objects


def activity_reposted_post(activity, post):
    repost_ids = _references(post, "retweeted")
    if repost_ids:
        return _included_objects(activity, "tweets").get(repost_ids[0])
    return None


def _post_text_and_entities(post):
    note = post.get("note_tweet")
    if isinstance(note, dict) and isinstance(note.get("text"), str):
        return note["text"], note.get("entities") or {}, note.get("display_text_range")
    text = post.get("text")
    return (text if isinstance(text, str) else ""), post.get("entities") or {}, post.get("display_text_range")


def activity_post_text(activity, post):
    text, entities, display_range = _post_text_and_entities(post)
    if _references(post, "retweeted"):
        original = activity_reposted_post(activity, post)
        if original is not None:
            return _post_text_and_entities(original)[0]
        prefix = RETWEET_PREFIX.match(text)
        return text[prefix.end():] if prefix else ""

    quote_ids = _references(post, "quoted")
    if quote_ids:
        if (
            isinstance(display_range, list) and len(display_range) == 2
            and all(isinstance(index, int) for index in display_range)
            and 0 <= display_range[0] <= display_range[1] <= len(text)
        ):
            text = text[display_range[0]:display_range[1]]
        for link in entities.get("urls") or []:
            if not isinstance(link, dict):
                continue
            expanded = POST_URL.match(str(link.get("expanded_url") or ""))
            short_url = str(link.get("url") or "")
            if expanded and expanded[1] in quote_ids and short_url:
                text = text.rstrip()
                if text == short_url or text.endswith(f" {short_url}"):
                    text = text.removesuffix(short_url).rstrip()
    return text


def activity_post_filter_mismatch(activity, post, content_types, post_filter):
    selected_types = post_filter["post_type"].split(",")
    relationship_types = content_types if selected_types == ["all"] else [
        kind for kind in content_types if kind in selected_types
    ]
    if not relationship_types:
        return "post_type"
    value = post_filter["identity_value"]
    if not value:
        return ""

    posts = _included_objects(activity, "tweets")
    author_ids = set()
    for relationship in relationship_types:
        reference_type = REFERENCE_TYPES.get(relationship)
        if not reference_type:
            continue
        post_ids = _references(post, reference_type)
        if relationship == "reply":
            if reply_post_id := post.get("in_reply_to_tweet_id"):
                post_ids.append(str(reply_post_id))
            if reply_user_id := post.get("in_reply_to_user_id"):
                author_ids.add(str(reply_user_id))
        for post_id in post_ids:
            if author_id := posts.get(post_id, {}).get("author_id"):
                author_ids.add(str(author_id))

    identity_type = post_filter["identity_type"]
    if identity_type == "user_id":
        candidates = author_ids
    else:
        users = _included_objects(activity, "users")
        field = "username" if identity_type == "username" else "name"
        candidates = {
            candidate.strip() for author_id in author_ids
            if isinstance(candidate := users.get(author_id, {}).get(field), str) and candidate.strip()
        }
    if not candidates:
        return "identity_unavailable"
    if value.casefold() not in {candidate.casefold() for candidate in candidates}:
        return "identity"
    return ""
