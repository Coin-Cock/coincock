"""One cancellable, account-bound Telegram history search."""
import asyncio
from datetime import datetime, timezone
import re
from uuid import uuid4

from pydantic import BaseModel, Field
from telethon import errors, functions, types, utils

from .telegram_past_store import TelegramPastStore


class PastRequest(BaseModel):
    account: str
    publisher: str
    venue: str
    topics: list[int]
    link: str
    count: int = Field(ge=1, le=2147483647)
    since: datetime | None


def message_topic(message, forum):
    reply = getattr(message, "reply_to", None)
    if getattr(reply, "forum_topic", False):
        return reply.reply_to_top_id or reply.reply_to_msg_id or 1
    return 1 if forum else None


def parse_link(link, chat_id):
    if not link:
        return "", 0
    match = re.fullmatch(
        r"https://t\.me/(?:c/([1-9]\d{0,15})|([a-zA-Z][a-zA-Z0-9_]{0,31}))/"
        r"(?:[1-9]\d{0,9}/)?([1-9]\d{0,9})/?(?:\?[^\s#]*)?", link)
    if not match:
        raise ValueError("invalid_link")
    private, username, message = match.groups()
    if private and utils.get_peer_id(types.PeerChannel(int(private))) != chat_id:
        raise ValueError("wrong_chat")
    if int(message) > 2147483647:
        raise ValueError("invalid_link")
    return username or "", int(message)


class TelegramPastSearch:
    def __init__(self, directory, capture, card, log):
        self.store = TelegramPastStore(directory)
        self.capture = capture
        self.card = card
        self.log = log
        self.task = None
        self.state = dict(busy=False, job="", publisher="", received=0, added=0, issue="")

    def guard(self, card_id):
        if self.task and card_id in (self.state["publisher"], self.state["venue"]):
            raise ValueError("busy")

    def start(self, query):
        if self.task:
            raise ValueError("busy")
        publisher = self.card(query.publisher)
        venue = self.card(query.venue)
        if not publisher or publisher["telegram_card_type"] != "private_chat" or not publisher["telegram_user_id"]:
            raise ValueError("invalid_card")
        if not venue or venue["telegram_card_type"] not in ("channel", "group") or not venue["telegram_peer_id"]:
            raise ValueError("invalid_card")
        if not set(query.topics).issubset({row["topic_id"] for row in venue["telegram_topics"]}):
            raise ValueError("invalid_card")
        if query.since and (not query.since.tzinfo or query.since >= datetime.now(timezone.utc)):
            raise ValueError("invalid_time")
        username, offset = parse_link(query.link, venue["telegram_peer_id"])
        self.state = dict(busy=True, job=uuid4().hex, publisher=query.publisher, venue=query.venue, topics=query.topics,
                          account=query.account, received=0, added=0, issue="")
        self.log("start", query.account, publisher["telegram_user_id"], venue["telegram_peer_id"], query.count)
        self.task = asyncio.create_task(self.capture(query.account, lambda client:
            self.fetch(client, query, publisher["telegram_user_id"], venue, username, offset)))
        self.task.add_done_callback(self.finish)
        return self.state.copy()

    def finish(self, task):
        self.task = None
        self.state["busy"] = False
        if task.cancelled():
            self.state["issue"] = "stopped"
        elif exc := task.exception():
            self.state["issue"] = "wrong_chat" if str(exc) == "wrong_chat" else "failed"
            self.log("error", type(exc).__name__, str(getattr(exc, "code", "")))
        self.log(self.state["issue"] or "complete", self.state["received"], self.state["added"])

    async def stop(self, job):
        task = self.task
        if task and job == self.state["job"]:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        return self.state.copy()

    async def request(self, call):
        while True:
            try:
                return await call()
            except (errors.FloodWaitError, errors.FloodPremiumWaitError) as exc:
                delay = max(1, exc.seconds)
                self.log("wait", delay)
                await asyncio.sleep(delay)

    async def fetch(self, client, query, user_id, venue, username, offset):
        chat_id = venue["telegram_peer_id"]
        peer = await self.request(lambda: client.get_input_entity(username or chat_id))
        if utils.get_peer_id(peer) != chat_id:
            raise ValueError("wrong_chat")
        is_channel = venue["telegram_card_type"] == "channel"
        sender = None if is_channel else await self.request(lambda: client.get_input_entity(user_id))
        name = venue["telegram_card_nickname"] or venue["telegram_object_name"]
        forum = bool(venue["telegram_topics"])
        while self.state["received"] < query.count:
            remaining = query.count - self.state["received"]
            if is_channel:
                # Telegram requires channel admin rights for server-side sender filtering.
                request = functions.messages.GetHistoryRequest(
                    peer=peer, offset_id=offset, offset_date=None, add_offset=0,
                    limit=100, max_id=0, min_id=0, hash=0)
            else:
                request = functions.messages.SearchRequest(
                    peer=peer, from_id=sender, q="", filter=types.InputMessagesFilterEmpty(),
                    min_date=None, max_date=None, offset_id=offset, add_offset=0,
                    limit=100 if query.topics else min(100, remaining), max_id=0, min_id=0, hash=0)
            page = await self.request(lambda: client(request))
            if any(chat.id == getattr(peer, "channel_id", None) and getattr(chat, "forum", False)
                   for chat in page.chats):
                forum = True
            messages = sorted((msg for msg in page.messages if msg.id > 0 and
                               (not offset or msg.id < offset)), key=lambda msg: -msg.id)
            if not messages:
                return
            offset = messages[-1].id
            rows = []
            exhausted = False
            for msg in messages:
                if not isinstance(msg, types.Message):
                    continue
                if query.since and msg.date < query.since:
                    exhausted = True
                    break
                if getattr(msg.from_id, "user_id", None) != user_id or utils.get_peer_id(msg.peer_id) != chat_id:
                    continue
                topic = message_topic(msg, forum)
                if query.topics and topic not in query.topics:
                    continue
                rows.append((query.publisher, chat_id, topic, msg.id, msg.message or "", name,
                             msg.date.astimezone(timezone.utc).isoformat()))
                if len(rows) == remaining:
                    break
            if rows:
                self.state["added"] += self.store.save(rows)
                self.state["received"] += len(rows)
            self.log("page", len(messages), self.state["received"], self.state["added"])
            if exhausted or self.state["received"] == query.count or isinstance(page, types.messages.Messages):
                return
            self.log("wait", 1)
            await asyncio.sleep(1)
