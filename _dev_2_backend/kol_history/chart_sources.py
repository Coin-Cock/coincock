import sqlite3


def source_text(source):
    record_id = source["record_id"]
    if source["platform"] == "twitter":
        if source["tab"] == "past":
            from twitter_monitor.twitter_past_search import twitter_past_publisher
            from twitter_monitor.twitter_past_store import twitter_past_store

            publisher = twitter_past_publisher(source["card_id"])
            return twitter_past_store.post_text(publisher["twitter_user_id"], record_id)

        from main_routers.twitter_monitor import get_twitter_monitor_service

        service = get_twitter_monitor_service()
        with service.twitter_chat_record_lock:
            record = service._chat_archive.find(record_id)
        return record["twitter_post_text"] if record else ""

    from main_routers.telegram_monitor import get_telegram_monitor_service

    service = get_telegram_monitor_service()
    if source["tab"] == "past":
        return service.past.store.message_text(source["card_id"], record_id)
    with service.telegram_chat_record_lock:
        record = service._chat_archive.find(record_id)
    if not record or record["telegram_account_id"] != source["account_id"]:
        return ""
    return record["telegram_text"]


def chart_previews(row):
    sources = [entry["source"] for entry in row["entries"]]
    if row["exit_at"]:
        sources.append(row["exit_source"])
    previews = {}
    for index, source in enumerate(sources, 1):
        if not source:
            continue
        try:
            text = " ".join((source_text(source) or "").split())
        except (KeyError, OSError, sqlite3.Error, ValueError):
            text = ""
        previews[index] = {"text": text[:48], "truncated": len(text) > 48}
    return previews
