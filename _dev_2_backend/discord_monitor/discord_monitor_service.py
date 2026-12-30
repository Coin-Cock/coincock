"""Independent Discord Bot monitor runtime."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import mimetypes
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import aiohttp
import discord
from main_modules.monitor_archive_store import MonitorArchive, delete_unused_attachments
from main_modules.social_monitor_keyword_rules import match_keyword_lists
from main_app.log_text import log_message
from main_app.social_monitor_log_text import monitor_log_entry, monitor_log_field, monitor_log_switch

from discord_monitor.discord_monitor_bridge import dispatch_discord_monitor_event
from strategies.alert_modules.social_monitor_notifications import notification_changes, notify_social_monitor_trigger
from discord_monitor.discord_monitor_log import (
    DISCORD_MONITOR_LOG_MARKER_BOOT_START,
    discord_monitor_log,
    discord_monitor_log_manager,
    write_discord_monitor_log_marker,
)
from discord_monitor.discord_monitor_paths import (
    DISCORD_MONITOR_CHAT_RECORD_DIR,
    DISCORD_MONITOR_CHAT_RECORD_SETTINGS_PATH,
    DISCORD_MONITOR_MEDIA_DIR,
    build_discord_monitor_card_avatar_path,
    build_discord_monitor_media_dir,
    list_discord_monitor_card_avatar_files,
)
from discord_monitor.discord_monitor_runner import (
    DiscordMonitorAccountRunner,
    build_discord_monitor_client,
)
from discord_monitor.discord_monitor_store import (
    discord_monitor_store,
    discord_monitor_utc_now_iso,
)


DISCORD_MONITOR_LOG_TAG_SYS = "DISCORD-SYS"
DISCORD_MONITOR_LOG_TAG_CARD = "DISCORD-CARD"
DISCORD_MONITOR_LOG_TAG_ACCOUNT = "DISCORD-ACCOUNT"
DISCORD_MONITOR_LOG_TAG_GROUP = "DISCORD-TASK-GROUP"
DISCORD_MONITOR_LOG_TAG_CHAT = "DISCORD-CHAT"
DISCORD_MONITOR_AVATAR_UPLOAD_LIMIT_BYTES = 2 * 1024 * 1024
DISCORD_MONITOR_AVATAR_MIME_EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
}
DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS = 10000


def _model_dict(value: Any) -> Dict[str, Any]:
    if value is None:
        return {}
    if hasattr(value, "model_dump"):
        return value.model_dump(exclude_unset=True, by_alias=False)
    return dict(value or {})


def _task_tag(discord_monitor_task_id: Any) -> str:
    return f"DISCORD-TASK-{str(discord_monitor_task_id or '').strip().upper()}"


def _discord_log(tag: str, action: str, *sections: str) -> None:
    discord_monitor_log(tag, monitor_log_entry(log_message(f"social_monitor.{action}"), *sections, prefix="DC"))


def _discord_task_change_log(action: str, task: Dict[str, Any], *changes: str) -> None:
    task_id = task["discord_monitor_task_id"]
    _discord_log(
        _task_tag(task_id), action, *changes,
        monitor_log_field("task", task.get("discord_task_alias") or task_id),
        monitor_log_field("account", task.get("discord_account_id")),
        monitor_log_field("target", task.get("discord_target_card_id") or task.get("discord_thread_id") or task.get("discord_channel_id")),
        monitor_log_field("group", task.get("discord_task_group_id")),
        monitor_log_switch("status", task.get("enabled")) if action != "task_deleted" else "",
        monitor_log_field("whitelist_count", len(task.get("discord_keywords") or [])),
        monitor_log_field("blacklist_count", len(task.get("discord_negative_keywords") or [])),
    )


def _event_id(discord_monitor_task_id: str) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    return f"{discord_monitor_task_id}_{timestamp}"


def _safe_filename(value: Any) -> str:
    name = Path(str(value or "file")).name
    safe = "".join(character if character.isalnum() or character in {".", "_", "-"} else "_" for character in name)
    return safe.strip(".") or "file"


def _resolve_media_file(raw_path: Any) -> Optional[Path]:
    try:
        media_root = DISCORD_MONITOR_MEDIA_DIR.resolve()
        media_path = Path(str(raw_path or "")).expanduser().resolve()
    except Exception:
        return None
    if media_root != media_path and media_root not in media_path.parents:
        return None
    return media_path if media_path.exists() and media_path.is_file() else None


def _media_item_metadata(attachment_index: int, raw_path: Any) -> Optional[Dict[str, Any]]:
    media_path = _resolve_media_file(raw_path)
    if media_path is None:
        return None
    mime_type = mimetypes.guess_type(str(media_path))[0] or "application/octet-stream"
    return {
        "attachment_index": attachment_index,
        "filename": media_path.name,
        "size": media_path.stat().st_size,
        "mime_type": mime_type,
        "is_image": mime_type.startswith("image/"),
    }


def _discord_embed_readable_text(embed: discord.Embed) -> str:
    parts: List[str] = []

    def append_part(value: Any) -> None:
        text = str(value or "").strip()
        if text:
            parts.append(text)

    append_part(embed.title)
    append_part(embed.description)
    append_part(getattr(getattr(embed, "author", None), "name", ""))
    append_part(getattr(getattr(embed, "provider", None), "name", ""))
    for field in getattr(embed, "fields", ()) or ():
        append_part(getattr(field, "name", ""))
        append_part(getattr(field, "value", ""))
    append_part(getattr(getattr(embed, "footer", None), "text", ""))
    timestamp = getattr(embed, "timestamp", None)
    if timestamp is not None:
        append_part(timestamp.isoformat())
    return "\n".join(parts)


def _discord_message_readable_text(message: discord.Message) -> str:
    plain_text = str(message.content or "")
    embed_parts = [
        text
        for embed in (message.embeds or [])
        if (text := _discord_embed_readable_text(embed))
    ]
    if not embed_parts:
        return plain_text
    return "\n".join([part for part in [plain_text, *embed_parts] if part])


def _keyword_match(
    text: str,
    *,
    mode: str,
    whitelist: List[str],
    blacklist: List[str],
) -> Dict[str, Any]:
    matched, keywords, _ = (
        match_keyword_lists(text, whitelist, blacklist, plus_is_and=False)
        if mode != "off" else (True, [], [])
    )
    return {"matched": matched, "keyword": keywords[0] if keywords else "", "keywords": keywords}


def _avatar_upload_file(avatar_bytes: bytes, content_type: Any) -> tuple[bytes, str, str]:
    if not avatar_bytes or len(avatar_bytes) > DISCORD_MONITOR_AVATAR_UPLOAD_LIMIT_BYTES:
        raise ValueError("discord_monitor_avatar_size_invalid")
    mime_type = str(content_type or "").split(";", 1)[0].strip().lower()
    extension = DISCORD_MONITOR_AVATAR_MIME_EXTENSIONS.get(mime_type)
    if extension is None:
        raise ValueError("discord_monitor_avatar_type_invalid")
    return avatar_bytes, mime_type, extension


class DiscordMonitorService:
    def __init__(self) -> None:
        self.discord_runners: Dict[str, DiscordMonitorAccountRunner] = {}
        self.discord_runtime_running = False
        self.discord_last_trigger_monotonic: Dict[str, float] = {}
        self.discord_service_lock = asyncio.Lock()
        self.discord_capture_locks: Dict[str, asyncio.Lock] = {}
        self.discord_chat_record_lock = threading.RLock()
        self._chat_archive = MonitorArchive(DISCORD_MONITOR_CHAT_RECORD_DIR / "discord_messages.sqlite3", "discord")
        settings = discord_monitor_store.get_discord_log_settings()
        discord_monitor_log_manager.apply_discord_log_settings(
            record_enabled=settings.get("record_enabled"),
            transport_enabled=settings.get("transport_enabled"),
        )

    async def build_discord_runtime_summary(self) -> Dict[str, Any]:
        return {
            "status": "running" if self.discord_runtime_running else "stopped",
            "running": self.discord_runtime_running,
            "accounts": [runner.build_discord_status_snapshot() for runner in self.discord_runners.values()],
            "service_state": discord_monitor_store.get_discord_service_state(),
        }

    async def _apply_runner_identity(self, runner: DiscordMonitorAccountRunner) -> None:
        identity = runner.build_discord_status_snapshot()
        if identity.get("bot_user_id"):
            try:
                discord_monitor_store.mark_discord_account_identity(runner.discord_account_id, identity)
            except KeyError:
                return

    async def _start_enabled_discord_runners_locked(self, accounts: list[tuple[dict, str]]) -> List[Dict[str, Any]]:
        runners = []
        for account, token in accounts:
            if not account.get("enabled"):
                continue
            account_id = str(account.get("discord_account_id") or "")
            runner = self.discord_runners.get(account_id)
            if runner is None:
                runner = DiscordMonitorAccountRunner(
                    discord_account=account,
                    bot_token=token,
                    discord_message_callback=self.process_discord_message,
                )
                self.discord_runners[account_id] = runner
            runners.append(runner)
        results = await asyncio.gather(*(runner.start_discord_runner() for runner in runners))
        for runner in runners:
            await self._apply_runner_identity(runner)
        return results

    async def _stop_discord_account_runner_locked(self, account_id: str) -> None:
        runner = self.discord_runners.pop(account_id, None)
        if runner is not None:
            await runner.stop_discord_runner()

    async def _sync_discord_account_runner(self, account_id: str) -> None:
        async with self.discord_service_lock:
            await self._stop_discord_account_runner_locked(account_id)
            if not self.discord_runtime_running:
                return
            account = discord_monitor_store.get_discord_account(account_id)
            if account and account["enabled"]:
                token = discord_monitor_store.get_discord_account_bot_token(account)
                await self._start_enabled_discord_runners_locked([(account, token)])

    async def _disconnect_all_discord_runners(self) -> List[Dict[str, Any]]:
        results = [await runner.stop_discord_runner() for runner in list(self.discord_runners.values())]
        self.discord_runners.clear()
        return results

    async def start_discord_runtime(self, *, restore_enabled: bool = False) -> Dict[str, Any]:
        async with self.discord_service_lock:
            if restore_enabled and (
                self.discord_runtime_running or not discord_monitor_store.get_discord_service_state()["runtime_enabled"]
            ):
                return {"status": "ok", "runtime": await self.build_discord_runtime_summary()}
            credentials = discord_monitor_store.load_discord_runtime_accounts()
            discord_monitor_store.set_discord_runtime_enabled(True)
            if not self.discord_runtime_running:
                write_discord_monitor_log_marker(DISCORD_MONITOR_LOG_MARKER_BOOT_START)
            self.discord_runtime_running = True
            accounts = await self._start_enabled_discord_runners_locked(credentials)
            discord_monitor_log(DISCORD_MONITOR_LOG_TAG_SYS, log_message("discord_monitor.runtime_started"))
            return {"status": "ok", "accounts": accounts, "runtime": await self.build_discord_runtime_summary()}

    async def stop_discord_runtime(self, *, persist_disabled: bool = True) -> Dict[str, Any]:
        async with self.discord_service_lock:
            self.discord_runtime_running = False
            try:
                if persist_disabled:
                    discord_monitor_store.set_discord_runtime_enabled(False)
            finally:
                accounts = await self._disconnect_all_discord_runners()
                self.discord_last_trigger_monotonic.clear()
            if persist_disabled:
                discord_monitor_log(DISCORD_MONITOR_LOG_TAG_SYS, log_message("discord_monitor.runtime_stopped"))
            return {"status": "ok", "accounts": accounts, "runtime": await self.build_discord_runtime_summary()}

    async def reload_discord_runtime(self) -> Dict[str, Any]:
        async with self.discord_service_lock:
            should_run = self.discord_runtime_running or bool(discord_monitor_store.get_discord_service_state().get("runtime_enabled"))
            credentials = discord_monitor_store.load_discord_runtime_accounts() if should_run else []
            stopped_accounts = await self._disconnect_all_discord_runners()
            self.discord_runtime_running = should_run
            accounts = await self._start_enabled_discord_runners_locked(credentials) if should_run else []
            _discord_log(DISCORD_MONITOR_LOG_TAG_SYS, "runtime_reloaded", monitor_log_field("transports", len(accounts)))
            return {"status": "ok", "stopped_accounts": stopped_accounts, "accounts": accounts, "runtime": await self.build_discord_runtime_summary()}

    def _merge_discord_account_runner_snapshot(self, account: Dict[str, Any]) -> Dict[str, Any]:
        snapshot = dict(account)
        account_id = str(snapshot.get("discord_account_id") or "")
        runner = self.discord_runners.get(account_id)
        if runner is None:
            snapshot.update({"connected": False, "status": "stopped", "error": ""})
            return snapshot
        runner_snapshot = runner.build_discord_status_snapshot()
        snapshot.update({
            "connected": bool(runner_snapshot.get("connected")),
            "status": str(runner_snapshot.get("status") or "stopped"),
            "error": str(runner_snapshot.get("error") or ""),
        })
        for key in ("bot_user_id", "bot_username", "bot_display_name"):
            value = runner_snapshot.get(key)
            if value not in {None, ""}:
                snapshot[key] = value
        return snapshot

    def _get_discord_account_snapshot(self, discord_account_id: str) -> Optional[Dict[str, Any]]:
        account = discord_monitor_store.get_discord_account_public_snapshot(discord_account_id)
        return self._merge_discord_account_runner_snapshot(account) if isinstance(account, dict) else None

    def build_discord_accounts_snapshot(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "accounts": [
                self._merge_discord_account_runner_snapshot(account)
                for account in discord_monitor_store.list_discord_accounts()
            ],
            "rows": discord_monitor_store.list_discord_account_layout_rows(),
        }

    def _build_discord_task_runtime_snapshot(self, task: Dict[str, Any]) -> Dict[str, Any]:
        discord_account_id = str(task.get("discord_account_id") or "").strip()
        runner = self.discord_runners.get(discord_account_id)
        runner_snapshot = runner.build_discord_status_snapshot() if runner is not None else {}
        runner_status = str(runner_snapshot.get("status") or "stopped")
        runner_connected = bool(runner_snapshot.get("connected"))
        runtime_ready = bool(
            task.get("enabled")
            and self.discord_runtime_running
            and runner_status == "running"
            and runner_connected
        )
        return {
            "discord_task_runtime_ready": runtime_ready,
            "discord_task_runtime_status": runner_status,
            "discord_task_runtime_connected": runner_connected,
        }

    def _discord_monitor_task_public_snapshot(self, task: Dict[str, Any]) -> Dict[str, Any]:
        snapshot = dict(task)
        snapshot.update(self._build_discord_task_runtime_snapshot(task))
        return snapshot

    async def create_discord_account(self, payload: Any) -> Dict[str, Any]:
        account = discord_monitor_store.create_discord_account(_model_dict(payload))
        _discord_log(DISCORD_MONITOR_LOG_TAG_ACCOUNT, "account_created", monitor_log_field("account", account.get("discord_account_id")))
        await self._sync_discord_account_runner(account["discord_account_id"])
        return {"status": "ok", "account": self._get_discord_account_snapshot(account["discord_account_id"]) or account}

    async def update_discord_account(self, discord_account_id: str, payload: Any) -> Dict[str, Any]:
        before = discord_monitor_store.get_discord_account(discord_account_id)
        updates = _model_dict(payload)
        account = discord_monitor_store.update_discord_account(discord_account_id, updates)
        _discord_log(DISCORD_MONITOR_LOG_TAG_ACCOUNT, "account_updated", monitor_log_field("account", account.get("discord_account_id")))
        connection_fields = ("enabled", "proxy_url", "enable_members_intent")
        if updates.get("bot_token") is not None or any(before[key] != account[key] for key in connection_fields):
            await self._sync_discord_account_runner(account["discord_account_id"])
        return {"status": "ok", "account": self._get_discord_account_snapshot(account["discord_account_id"]) or account}

    async def delete_discord_account(self, discord_account_id: str) -> Dict[str, Any]:
        account = discord_monitor_store.delete_discord_account(discord_account_id)
        async with self.discord_service_lock:
            await self._stop_discord_account_runner_locked(account["discord_account_id"])
        _discord_log(DISCORD_MONITOR_LOG_TAG_ACCOUNT, "account_deleted", monitor_log_field("account", account.get("discord_account_id")))
        return {"status": "ok", "account": account, "rows": discord_monitor_store.list_discord_account_layout_rows()}

    def save_discord_account_layout(self, payload: Any) -> Dict[str, Any]:
        rows = discord_monitor_store.save_discord_account_layout_rows(_model_dict(payload).get("rows"))
        _discord_log(DISCORD_MONITOR_LOG_TAG_ACCOUNT, "account_layout_updated")
        return {"status": "ok", "rows": rows}

    def _get_capture_lock(self, discord_account_id: str) -> asyncio.Lock:
        account_id = str(discord_account_id or "").strip()
        lock = self.discord_capture_locks.get(account_id)
        if lock is None:
            lock = asyncio.Lock()
            self.discord_capture_locks[account_id] = lock
        return lock

    async def _run_with_discord_capture_client(
        self,
        discord_account_id: str,
        callback: Any,
        *,
        require_members_intent: bool = False,
    ) -> Any:
        account_id = str(discord_account_id or "").strip()
        runner = self.discord_runners.get(account_id)
        client = runner.discord_client if runner is not None else None
        lock = self._get_capture_lock(account_id)
        client_has_members_intent = bool(client and client.intents.members)
        if (
            client is not None
            and not client.is_closed()
            and client.is_ready()
            and (not require_members_intent or client_has_members_intent)
        ):
            async with lock:
                return await callback(client)
        account = discord_monitor_store.get_discord_account(account_id)
        if not isinstance(account, dict):
            raise KeyError("discord_account_not_found")
        token = discord_monitor_store.get_discord_account_bot_token(account)
        temporary_client = build_discord_monitor_client(
            proxy_url=str(account.get("proxy_url") or ""),
            enable_members_intent=account["enable_members_intent"],
        )
        start_task = asyncio.create_task(temporary_client.start(token, reconnect=False))
        ready_task = asyncio.create_task(temporary_client.wait_until_ready())
        try:
            done, _ = await asyncio.wait(
                {start_task, ready_task},
                timeout=15.0,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if ready_task not in done:
                if start_task in done:
                    await start_task
                raise ValueError("discord_capture_client_not_ready")
            async with lock:
                return await callback(temporary_client)
        finally:
            ready_task.cancel()
            if not temporary_client.is_closed():
                try:
                    await temporary_client.close()
                except Exception:
                    pass
            if not start_task.done():
                try:
                    await asyncio.wait_for(start_task, timeout=5.0)
                except Exception:
                    start_task.cancel()

    @staticmethod
    def _guild_snapshot(guild: discord.Guild) -> Dict[str, Any]:
        icon = getattr(guild, "icon", None)
        return {
            "discord_guild_id": int(guild.id),
            "discord_guild_name": str(guild.name or ""),
            "discord_guild_icon_url": str(icon.url) if icon is not None else "",
        }

    async def list_discord_capture_guilds(self, discord_account_id: str) -> Dict[str, Any]:
        async def collect(client: discord.Client) -> Dict[str, Any]:
            guilds = sorted((self._guild_snapshot(guild) for guild in client.guilds), key=lambda item: item["discord_guild_name"].lower())
            return {"status": "ok", "discord_account_id": discord_account_id, "guilds": guilds}
        result = await self._run_with_discord_capture_client(discord_account_id, collect)
        _discord_log(
            DISCORD_MONITOR_LOG_TAG_CARD, "capture_servers_completed",
            monitor_log_field("account", discord_account_id), monitor_log_field("count", len(result["guilds"])),
        )
        return result

    async def list_discord_capture_channels(self, discord_account_id: str, discord_guild_id: Any) -> Dict[str, Any]:
        guild_id = int(discord_guild_id or 0)
        if not guild_id:
            raise ValueError("discord_guild_id_required")

        async def collect(client: discord.Client) -> Dict[str, Any]:
            guild = client.get_guild(guild_id)
            if guild is None:
                raise KeyError("discord_guild_not_found")
            channels: List[Dict[str, Any]] = []
            for channel in [*guild.text_channels, *getattr(guild, "forums", []), *getattr(guild, "threads", [])]:
                channel_id = int(channel.id)
                if any(item["discord_channel_id"] == channel_id for item in channels):
                    continue
                is_thread = isinstance(channel, discord.Thread)
                channels.append({
                    "discord_channel_id": channel_id,
                    "discord_guild_id": guild_id,
                    "discord_channel_name": str(channel.name or ""),
                    "discord_channel_type": "thread" if is_thread else str(getattr(channel, "type", "text")),
                    "discord_parent_channel_id": int(getattr(channel, "parent_id", 0) or 0),
                    "discord_thread_id": channel_id if is_thread else 0,
                })
            channels.sort(key=lambda item: (item["discord_channel_type"], item["discord_channel_name"].lower()))
            return {
                "status": "ok",
                "discord_account_id": discord_account_id,
                "discord_guild_id": guild_id,
                "channels": channels,
            }
        result = await self._run_with_discord_capture_client(discord_account_id, collect)
        _discord_log(
            DISCORD_MONITOR_LOG_TAG_CARD, "capture_channels_completed",
            monitor_log_field("account", discord_account_id), monitor_log_field("server", guild_id),
            monitor_log_field("count", len(result["channels"])),
        )
        return result

    async def list_discord_capture_members(self, discord_account_id: str, discord_guild_id: Any) -> Dict[str, Any]:
        guild_id = int(discord_guild_id or 0)
        if not guild_id:
            raise ValueError("discord_guild_id_required")
        account = discord_monitor_store.get_discord_account(discord_account_id)
        if not isinstance(account, dict):
            raise KeyError("discord_account_not_found")
        if not account["enable_members_intent"]:
            _discord_log(
                DISCORD_MONITOR_LOG_TAG_CARD, "capture_unavailable",
                monitor_log_field("account", discord_account_id), monitor_log_field("server", guild_id),
                log_message("social_monitor.members_intent_disabled"),
            )
            return {
                "status": "ok",
                "discord_account_id": discord_account_id,
                "discord_guild_id": guild_id,
                "members": [],
                "unavailable": True,
                "reason": "discord_members_intent_disabled",
            }

        async def collect(client: discord.Client) -> Dict[str, Any]:
            guild = client.get_guild(guild_id)
            if guild is None:
                raise KeyError("discord_guild_not_found")
            members: List[Dict[str, Any]] = []
            try:
                async for member in guild.fetch_members(limit=None):
                    members.append({
                        "discord_user_id": int(member.id),
                        "discord_username": str(member.name or ""),
                        "discord_display_name": str(member.display_name or member.name or ""),
                        "discord_avatar_url": str(member.display_avatar.url),
                        "discord_is_bot": bool(member.bot),
                    })
            except Exception as exc:
                _discord_log(
                    DISCORD_MONITOR_LOG_TAG_CARD, "capture_unavailable",
                    monitor_log_field("account", discord_account_id),
                    monitor_log_field("server", guild_id),
                    monitor_log_field("error_type", type(exc).__name__),
                )
                return {
                    "status": "ok",
                    "discord_account_id": discord_account_id,
                    "discord_guild_id": guild_id,
                    "members": [],
                    "unavailable": True,
                    "reason": "discord_members_unavailable",
                }
            members.sort(key=lambda item: item["discord_display_name"].lower())
            return {
                "status": "ok",
                "discord_account_id": discord_account_id,
                "discord_guild_id": guild_id,
                "members": members,
                "unavailable": False,
                "reason": "",
            }
        result = await self._run_with_discord_capture_client(
            discord_account_id,
            collect,
            require_members_intent=True,
        )
        if not result.get("unavailable"):
            _discord_log(
                DISCORD_MONITOR_LOG_TAG_CARD, "capture_members_completed",
                monitor_log_field("account", discord_account_id), monitor_log_field("server", guild_id),
                monitor_log_field("count", len(result["members"])),
            )
        return result

    def list_discord_monitor_cards(self) -> Dict[str, Any]:
        return {"status": "ok", "cards": discord_monitor_store.list_discord_monitor_cards()}

    async def create_discord_monitor_card(self, payload: Any) -> Dict[str, Any]:
        card = discord_monitor_store.upsert_discord_monitor_card(_model_dict(payload))
        _discord_log(DISCORD_MONITOR_LOG_TAG_CARD, "card_created", monitor_log_field("card_id", card.get("discord_card_id")))
        return {"status": "ok", "card": card}

    def update_discord_monitor_card(self, discord_card_id: str, payload: Any) -> Dict[str, Any]:
        card = discord_monitor_store.update_discord_monitor_card(discord_card_id, _model_dict(payload))
        _discord_log(DISCORD_MONITOR_LOG_TAG_CARD, "card_updated", monitor_log_field("card_id", card.get("discord_card_id")))
        return {"status": "ok", "card": card}

    def delete_discord_monitor_card(self, discord_card_id: str) -> Dict[str, Any]:
        card = discord_monitor_store.delete_discord_monitor_card(discord_card_id)
        _discord_log(DISCORD_MONITOR_LOG_TAG_CARD, "card_deleted", monitor_log_field("card_id", card.get("discord_card_id")))
        return {"status": "ok", "card": card}

    async def download_discord_monitor_card_avatar(self, discord_card_id: str) -> Dict[str, Any]:
        card = discord_monitor_store.get_discord_monitor_card(discord_card_id)
        if not isinstance(card, dict):
            raise KeyError("discord_monitor_card_not_found")
        avatar_url = str(card.get("discord_avatar_url") or "").strip()
        host = urlparse(avatar_url).hostname or ""
        if host not in {"cdn.discordapp.com", "media.discordapp.net"}:
            raise ValueError("discord_monitor_card_avatar_url_invalid")
        async with aiohttp.ClientSession() as session:
            async with session.get(avatar_url, timeout=aiohttp.ClientTimeout(total=20.0)) as response:
                content = await response.read()
                content_type = response.headers.get("content-type") or ""
        content, mime_type, extension = _avatar_upload_file(content, content_type)
        discord_monitor_store.clear_discord_monitor_card_avatar(discord_card_id)
        avatar_path = build_discord_monitor_card_avatar_path(discord_card_id, extension)
        avatar_path.write_bytes(content)
        result = discord_monitor_store.update_discord_monitor_card_avatar(discord_card_id, mime=mime_type, extension=extension)
        _discord_log(DISCORD_MONITOR_LOG_TAG_CARD, "avatar_saved", monitor_log_field("card_id", discord_card_id))
        return {"status": "ok", "card": result}

    def upload_discord_monitor_card_avatar(self, discord_card_id: str, avatar_bytes: bytes, content_type: Any) -> Dict[str, Any]:
        content, mime_type, extension = _avatar_upload_file(avatar_bytes, content_type)
        discord_monitor_store.clear_discord_monitor_card_avatar(discord_card_id)
        build_discord_monitor_card_avatar_path(discord_card_id, extension).write_bytes(content)
        card = discord_monitor_store.update_discord_monitor_card_avatar(discord_card_id, mime=mime_type, extension=extension)
        _discord_log(DISCORD_MONITOR_LOG_TAG_CARD, "avatar_saved", monitor_log_field("card_id", discord_card_id))
        return {"status": "ok", "card": card}

    def delete_discord_monitor_card_avatar(self, discord_card_id: str) -> Dict[str, Any]:
        card = discord_monitor_store.clear_discord_monitor_card_avatar(discord_card_id)
        _discord_log(DISCORD_MONITOR_LOG_TAG_CARD, "avatar_deleted", monitor_log_field("card_id", discord_card_id))
        return {"status": "ok", "card": card}

    def get_discord_monitor_card_avatar_file(self, discord_card_id: str) -> Dict[str, Any]:
        card = discord_monitor_store.get_discord_monitor_card(discord_card_id)
        if not isinstance(card, dict):
            raise KeyError("discord_monitor_card_not_found")
        extension = str(card.get("discord_avatar_extension") or "").lower().lstrip(".")
        avatar_path = next((path for path in list_discord_monitor_card_avatar_files(discord_card_id) if path.suffix.lower().lstrip(".") == extension), None)
        if not extension or avatar_path is None:
            raise KeyError("discord_monitor_card_avatar_not_found")
        return {"path": avatar_path, "media_type": str(card.get("discord_avatar_mime") or "application/octet-stream")}

    def build_discord_monitor_tasks_snapshot(self) -> Dict[str, Any]:
        return {
            "status": "ok",
            "tasks": [
                self._discord_monitor_task_public_snapshot(task)
                for task in discord_monitor_store.list_discord_monitor_tasks()
            ],
            "task_groups": discord_monitor_store.list_discord_monitor_task_groups(),
            "default_task_group_id": discord_monitor_store.get_discord_monitor_default_task_group_id(),
        }

    async def create_discord_monitor_task(self, payload: Any) -> Dict[str, Any]:
        task = discord_monitor_store.create_discord_monitor_task(_model_dict(payload))
        _discord_task_change_log("task_created", task)
        return {
            "status": "ok",
            "task": self._discord_monitor_task_public_snapshot(task),
            "task_groups": discord_monitor_store.list_discord_monitor_task_groups(),
        }

    async def update_discord_monitor_task(self, discord_monitor_task_id: str, payload: Any) -> Dict[str, Any]:
        before = discord_monitor_store.get_discord_monitor_task(discord_monitor_task_id) or {}
        task = discord_monitor_store.update_discord_monitor_task(discord_monitor_task_id, _model_dict(payload))
        action = "task_updated"
        if before.get("enabled") != task.get("enabled"):
            action = "task_resumed" if task.get("enabled") else "task_paused"
        _discord_task_change_log(action, task, *notification_changes(before["notification"], task["notification"]))
        return {
            "status": "ok",
            "task": self._discord_monitor_task_public_snapshot(task),
            "task_groups": discord_monitor_store.list_discord_monitor_task_groups(),
        }

    async def delete_discord_monitor_task(self, discord_monitor_task_id: str) -> Dict[str, Any]:
        task = discord_monitor_store.delete_discord_monitor_task(discord_monitor_task_id)
        _discord_task_change_log("task_deleted", task)
        return {
            "status": "ok",
            "task": self._discord_monitor_task_public_snapshot(task),
            "task_groups": discord_monitor_store.list_discord_monitor_task_groups(),
        }

    def create_discord_monitor_task_group(self, payload: Any) -> Dict[str, Any]:
        group = discord_monitor_store.create_discord_monitor_task_group(_model_dict(payload))
        _discord_log(DISCORD_MONITOR_LOG_TAG_GROUP, "group_created", monitor_log_field("group", group.get("discord_task_group_id")))
        return self.build_discord_monitor_tasks_snapshot()

    def update_discord_monitor_task_group(self, discord_task_group_id: str, payload: Any) -> Dict[str, Any]:
        group = discord_monitor_store.update_discord_monitor_task_group(discord_task_group_id, _model_dict(payload))
        _discord_log(DISCORD_MONITOR_LOG_TAG_GROUP, "group_updated", monitor_log_field("group", group.get("discord_task_group_id")))
        return self.build_discord_monitor_tasks_snapshot()

    def delete_discord_monitor_task_group(self, discord_task_group_id: str) -> Dict[str, Any]:
        group = discord_monitor_store.delete_discord_monitor_task_group(discord_task_group_id)
        _discord_log(DISCORD_MONITOR_LOG_TAG_GROUP, "group_deleted", monitor_log_field("group", group.get("discord_task_group_id")))
        return self.build_discord_monitor_tasks_snapshot()

    def save_discord_monitor_task_group_layout(self, payload: Any) -> Dict[str, Any]:
        discord_monitor_store.save_discord_monitor_task_group_layout(_model_dict(payload))
        _discord_log(DISCORD_MONITOR_LOG_TAG_GROUP, "group_layout_updated")
        return self.build_discord_monitor_tasks_snapshot()

    def get_discord_monitor_global_keywords(self) -> Dict[str, Any]:
        return {"status": "ok", "global_keywords": discord_monitor_store.get_discord_monitor_global_keywords()}

    def update_discord_monitor_global_keywords(self, payload: Any) -> Dict[str, Any]:
        keywords = discord_monitor_store.update_discord_monitor_global_keywords(_model_dict(payload))
        _discord_log(
            DISCORD_MONITOR_LOG_TAG_SYS, "global_keywords_updated",
            monitor_log_field("blacklist_count", len(keywords.get("blacklist_keywords") or [])),
            monitor_log_field("whitelist_count", len(keywords.get("whitelist_keywords") or [])),
        )
        return {"status": "ok", "global_keywords": keywords}

    def build_discord_log_settings(self) -> Dict[str, Any]:
        settings = discord_monitor_store.get_discord_log_settings()
        return {
            "record_enabled": bool(settings.get("record_enabled")),
            "transport_enabled": bool(settings.get("transport_enabled")),
            "max_seq": discord_monitor_log_manager.build_discord_log_settings_response().get("max_seq", 0),
        }

    def update_discord_log_settings(self, payload: Any) -> Dict[str, Any]:
        request = _model_dict(payload)
        before = discord_monitor_store.get_discord_log_settings()
        settings = discord_monitor_store.update_discord_log_settings(
            record_enabled=request.get("record_enabled"),
            transport_enabled=request.get("transport_enabled"),
        )
        response = discord_monitor_log_manager.apply_discord_log_settings(
            record_enabled=settings.get("record_enabled"),
            transport_enabled=settings.get("transport_enabled"),
        )
        if any(before.get(key) != settings.get(key) for key in ("record_enabled", "transport_enabled")):
            _discord_log(
                DISCORD_MONITOR_LOG_TAG_SYS, "settings_updated",
                monitor_log_switch("record_logs", settings.get("record_enabled")),
                monitor_log_switch("show_logs", settings.get("transport_enabled")),
            )
        return response

    def get_discord_logs(self, after_seq: int = -1) -> Dict[str, Any]:
        return discord_monitor_log_manager.get_discord_logs(after_seq)

    def clear_discord_logs(self) -> Dict[str, Any]:
        return discord_monitor_log_manager.clear_discord_logs()

    def list_discord_monitor_events(self, discord_monitor_task_id: str = "", limit: int = 200) -> List[Dict[str, Any]]:
        return discord_monitor_store.list_discord_monitor_events(
            discord_monitor_task_id=discord_monitor_task_id,
            limit=limit,
        )

    def _read_chat_record_settings_locked(self) -> Dict[str, Any]:
        if not DISCORD_MONITOR_CHAT_RECORD_SETTINGS_PATH.exists():
            return {"max_records": DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS}
        payload = json.loads(DISCORD_MONITOR_CHAT_RECORD_SETTINGS_PATH.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise RuntimeError("discord_chat_record_settings_invalid")
        try:
            max_records = int(payload.get("max_records") or DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS)
        except (TypeError, ValueError):
            max_records = DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS
        return {"max_records": max(1, min(max_records, 100000))}

    def _write_chat_record_settings_locked(self, settings: Dict[str, Any]) -> None:
        DISCORD_MONITOR_CHAT_RECORD_SETTINGS_PATH.write_text(
            json.dumps(settings, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _record_media_file_items(record: Dict[str, Any]) -> List[tuple[int, Path]]:
        raw_paths = record.get("discord_media_paths")
        values = raw_paths if isinstance(raw_paths, list) else [record.get("discord_media_path")]
        return [
            (attachment_index, media_path)
            for attachment_index, raw_path in enumerate(values)
            if (media_path := _resolve_media_file(raw_path)) is not None
        ]

    @classmethod
    def _record_media_paths(cls, record: Dict[str, Any]) -> List[Path]:
        return [media_path for _, media_path in cls._record_media_file_items(record)]

    @classmethod
    def _record_public_media_items(cls, record: Dict[str, Any]) -> List[Dict[str, Any]]:
        return [
            media_item
            for attachment_index, media_path in cls._record_media_file_items(record)
            if (media_item := _media_item_metadata(attachment_index, media_path)) is not None
        ]

    def _storage_usage_locked(self) -> Dict[str, int]:
        media_bytes = sum(path.stat().st_size for path in DISCORD_MONITOR_MEDIA_DIR.rglob("*") if path.is_file())
        return {"record_count": self._chat_archive.count(), "record_bytes": self._chat_archive.size(), "media_bytes": media_bytes}

    def _append_chat_record(self, record: Dict[str, Any]) -> None:
        with self.discord_chat_record_lock:
            limit = self._read_chat_record_settings_locked()["max_records"]
            _, paths = self._chat_archive.append(record, self._record_media_paths(record), limit)
            delete_unused_attachments(paths, DISCORD_MONITOR_MEDIA_DIR)

    async def _append_discord_monitor_chat_record(self, discord_task: Dict[str, Any], discord_event: Dict[str, Any]) -> None:
        task_id = str(discord_task.get("discord_monitor_task_id") or "")
        if not task_id:
            return
        target_card = discord_monitor_store.get_discord_monitor_card(discord_task.get("discord_target_card_id", "")) or {}
        sender_card = discord_monitor_store.get_discord_monitor_card(discord_task.get("discord_sender_card_id", "")) or {}
        channel_name = str(target_card.get("discord_card_nickname") or target_card.get("discord_object_name") or discord_event.get("discord_channel_name") or discord_event.get("discord_channel_id") or "")
        sender_name = str(sender_card.get("discord_card_nickname") or sender_card.get("discord_display_name") or discord_event.get("discord_sender_display_name") or discord_event.get("discord_sender_id") or "")
        record = {
            "discord_record_id": str(discord_event.get("discord_event_id") or ""),
            "discord_monitor_task_id": task_id,
            "discord_task_alias": str(discord_task.get("discord_task_alias") or ""),
            "discord_task_display_label": str(discord_task.get("discord_task_alias") or task_id),
            "discord_account_id": str(discord_event.get("discord_account_id") or ""),
            "discord_guild_id": discord_event.get("discord_guild_id"),
            "discord_channel_id": discord_event.get("discord_channel_id"),
            "discord_thread_id": discord_event.get("discord_thread_id"),
            "discord_target_display_name": channel_name,
            "discord_sender_id": discord_event.get("discord_sender_id"),
            "discord_sender_display_name": sender_name,
            "discord_message_id": discord_event.get("discord_message_id"),
            "discord_text": str(discord_event.get("discord_text") or ""),
            "discord_media_kind": str(discord_event.get("discord_media_kind") or ""),
            "discord_media_path": str(discord_event.get("discord_media_path") or ""),
            "discord_media_paths": list(discord_event.get("discord_media_paths") or []),
            "discord_keyword": str(discord_event.get("discord_keyword") or ""),
            "received_at": str(discord_event.get("received_at") or discord_monitor_utc_now_iso()),
            "created_at": discord_monitor_utc_now_iso(),
        }
        record["discord_record_object_key"] = "|".join(
            str(record.get(key) or "")
            for key in ("discord_account_id", "discord_guild_id", "discord_channel_id", "discord_thread_id")
        )
        await asyncio.to_thread(self._append_chat_record, record)

    def list_discord_monitor_chat_records(
        self, discord_account_id: str, page: int, page_size: int,
    ) -> Dict[str, Any]:
        account_id = str(discord_account_id or "").strip()
        tasks = {task["discord_monitor_task_id"]: task for task in discord_monitor_store.list_discord_monitor_tasks()}
        records: List[Dict[str, Any]] = []
        with self.discord_chat_record_lock:
            page_records, pagination = self._chat_archive.page(account_id, page, page_size)
            for record in page_records:
                task_id = str(record.get("discord_monitor_task_id") or "")
                task = tasks.get(task_id)
                record["discord_task_display_label"] = str(
                    task.get("discord_task_alias") or task_id if isinstance(task, dict) else record.get("discord_task_display_label") or task_id
                )
                record["discord_record_object_key"] = str(record.get("discord_record_object_key") or "")
                record["discord_media_items"] = self._record_public_media_items(record)
                record.pop("discord_media_path", None)
                record.pop("discord_media_paths", None)
                records.append(record)
            return {
                "status": "ok",
                "records": records,
                "pagination": pagination,
                "storage_usage": self._storage_usage_locked(),
            }

    def get_discord_monitor_chat_record_settings(self) -> Dict[str, Any]:
        with self.discord_chat_record_lock:
            return {"status": "ok", "settings": self._read_chat_record_settings_locked()}

    def update_discord_monitor_chat_record_settings(self, payload: Any) -> Dict[str, Any]:
        try:
            requested_max = int(_model_dict(payload).get("max_records") or DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS)
        except (TypeError, ValueError):
            requested_max = DISCORD_MONITOR_CHAT_RECORD_DEFAULT_MAX_RECORDS
        with self.discord_chat_record_lock:
            settings = {"max_records": max(1, min(requested_max, 100000))}
            self._write_chat_record_settings_locked(settings)
            deleted = self._prune_chat_records_locked()
            _discord_log(
                DISCORD_MONITOR_LOG_TAG_CHAT, "archive_settings_updated",
                monitor_log_field("limit", settings["max_records"]), monitor_log_field("deleted", deleted),
            )
            return {"status": "ok", "settings": settings}

    def _delete_chat_records_locked(self, **filters) -> Dict[str, int]:
        count, paths = self._chat_archive.delete(**filters)
        return {"deleted_count": count, **delete_unused_attachments(paths, DISCORD_MONITOR_MEDIA_DIR)}

    def _prune_chat_records_locked(self) -> int:
        count, paths = self._chat_archive.prune(self._read_chat_record_settings_locked()["max_records"])
        delete_unused_attachments(paths, DISCORD_MONITOR_MEDIA_DIR)
        return count

    def clear_discord_monitor_chat_records(self) -> Dict[str, Any]:
        with self.discord_chat_record_lock:
            result = self._delete_chat_records_locked()
            for media_path in sorted(DISCORD_MONITOR_MEDIA_DIR.rglob("*"), key=lambda path: len(path.parts), reverse=True):
                try:
                    if media_path.is_file():
                        media_path.unlink()
                    elif media_path.is_dir() and media_path != DISCORD_MONITOR_MEDIA_DIR:
                        media_path.rmdir()
                except OSError:
                    continue
            _discord_log(DISCORD_MONITOR_LOG_TAG_CHAT, "archive_cleared", monitor_log_field("deleted", result["deleted_count"]))
            return {"status": "ok", **result}

    def delete_discord_monitor_chat_record(self, discord_record_id: str) -> Dict[str, Any]:
        record_id = str(discord_record_id or "").strip()
        with self.discord_chat_record_lock:
            result = self._delete_chat_records_locked(record_id=record_id)
            _discord_log(
                DISCORD_MONITOR_LOG_TAG_CHAT, "archive_deleted",
                monitor_log_field("record_id", record_id), monitor_log_field("deleted", result["deleted_count"]),
            )
            return {"status": "ok", **result}

    def delete_discord_monitor_chat_records_by_object(self, payload: Any) -> Dict[str, Any]:
        request = _model_dict(payload)
        object_key = str(request.get("object_key") or "").strip()
        account_id = str(request.get("discord_account_id") or "").strip()
        with self.discord_chat_record_lock:
            result = self._delete_chat_records_locked(object_key=object_key or None, account_id=account_id or None)
            _discord_log(
                DISCORD_MONITOR_LOG_TAG_CHAT, "archive_deleted",
                monitor_log_field("target", object_key), monitor_log_field("account", account_id),
                monitor_log_field("deleted", result["deleted_count"]),
            )
            return {"status": "ok", **result}

    def get_discord_monitor_chat_record_file(
        self,
        discord_record_id: str,
        purpose: str = "",
        attachment_index: int = 0,
    ) -> Dict[str, Any]:
        if isinstance(attachment_index, bool) or not isinstance(attachment_index, int) or attachment_index < 0:
            raise ValueError("discord_chat_record_attachment_index_invalid")
        with self.discord_chat_record_lock:
            record = self._chat_archive.find(str(discord_record_id or "").strip())
        if record is None:
            raise KeyError("discord_chat_record_not_found")
        media_path = next(
            (
                path
                for recorded_attachment_index, path in self._record_media_file_items(record)
                if recorded_attachment_index == attachment_index
            ),
            None,
        )
        if media_path is None:
            raise KeyError("discord_chat_record_attachment_not_found")
        return {
            "path": media_path,
            "filename": media_path.name,
            "media_type": mimetypes.guess_type(str(media_path))[0] or "application/octet-stream",
        }

    @staticmethod
    def _task_keywords(task: Dict[str, Any], global_keywords: Dict[str, Any]) -> tuple[List[str], List[str]]:
        whitelist = list(task.get("discord_keywords") or [])
        blacklist = list(task.get("discord_negative_keywords") or [])
        if task.get("discord_use_global_keywords", True):
            whitelist.extend(global_keywords.get("whitelist_keywords") or [])
            blacklist.extend(global_keywords.get("blacklist_keywords") or [])
        return whitelist, blacklist

    async def _download_discord_message_attachments(self, task_id: str, message: discord.Message) -> tuple[str, List[str]]:
        if not message.attachments:
            return "", []
        media_dir = build_discord_monitor_media_dir(task_id)
        paths: List[str] = []
        for index, attachment in enumerate(message.attachments):
            target_path = media_dir / f"{message.id}_{index}_{_safe_filename(attachment.filename)}"
            try:
                await attachment.save(target_path, use_cached=False)
                paths.append(str(target_path))
            except Exception as exc:
                _discord_log(_task_tag(task_id), "media_failed", monitor_log_field("error_type", type(exc).__name__))
        return "attachments", paths

    async def _match_discord_task_message(
        self,
        *,
        discord_account_id: str,
        discord_task: Dict[str, Any],
        discord_global_keywords: Dict[str, Any],
        message: discord.Message,
    ) -> Optional[Dict[str, Any]]:
        if not discord_task.get("enabled") or str(discord_task.get("discord_account_id") or "") != discord_account_id:
            return None
        guild_id = int(message.guild.id) if message.guild is not None else 0
        channel_id = int(message.channel.id)
        thread_id = channel_id if isinstance(message.channel, discord.Thread) else 0
        parent_channel_id = int(getattr(message.channel, "parent_id", 0) or 0)
        task_guild_id = int(discord_task.get("discord_guild_id") or 0)
        task_channel_id = int(discord_task.get("discord_channel_id") or 0)
        task_thread_id = int(discord_task.get("discord_thread_id") or 0)
        if task_guild_id and task_guild_id != guild_id:
            return None
        if task_thread_id and task_thread_id != thread_id:
            return None
        if task_channel_id and task_channel_id not in {channel_id, parent_channel_id}:
            return None
        sender_id = int(message.author.id)
        task_sender_id = discord_task.get("discord_sender_id")
        if task_sender_id is not None and int(task_sender_id) != sender_id:
            return None
        mode = str(discord_task.get("discord_keyword_mode") or "off").lower()
        whitelist, blacklist = self._task_keywords(discord_task, discord_global_keywords)
        message_text = _discord_message_readable_text(message)
        keyword_result = _keyword_match(message_text, mode=mode, whitelist=whitelist, blacklist=blacklist)
        if not keyword_result["matched"]:
            return None
        task_id = str(discord_task.get("discord_monitor_task_id") or "")
        cooldown = float(discord_task.get("discord_trigger_cool_down_seconds") or 0.0)
        if cooldown > 0:
            now = asyncio.get_running_loop().time()
            previous = self.discord_last_trigger_monotonic.get(task_id)
            if previous is not None and now - previous < cooldown:
                return None
            self.discord_last_trigger_monotonic[task_id] = now
        event_id = _event_id(task_id)
        notify_social_monitor_trigger("discord", discord_task, event_id)
        media_kind = ""
        media_paths: List[str] = []
        if discord_task.get("discord_enable_media"):
            media_kind, media_paths = await self._download_discord_message_attachments(task_id, message)
        return {
            "discord_monitor_task_id": task_id,
            "discord_account_id": discord_account_id,
            "discord_guild_id": guild_id,
            "discord_channel_id": channel_id,
            "discord_thread_id": thread_id,
            "discord_parent_channel_id": parent_channel_id,
            "discord_channel_name": str(getattr(message.channel, "name", "") or ""),
            "discord_sender_id": sender_id,
            "discord_sender_display_name": str(getattr(message.author, "display_name", "") or message.author.name or ""),
            "discord_message_id": int(message.id),
            "discord_text": message_text,
            "discord_media_kind": media_kind,
            "discord_media_path": media_paths[0] if media_paths else "",
            "discord_media_paths": media_paths,
            "discord_keyword": keyword_result["keyword"],
            "discord_matched_keywords": keyword_result["keywords"],
            "received_at": discord_monitor_utc_now_iso(),
            "discord_event_id": event_id,
        }

    async def process_discord_message(self, discord_account_id: str, message: discord.Message) -> None:
        discord_tasks = discord_monitor_store.list_discord_monitor_tasks()
        global_keywords = discord_monitor_store.get_discord_monitor_global_keywords()
        for discord_task in discord_tasks:
            try:
                discord_event = await self._match_discord_task_message(
                    discord_account_id=discord_account_id,
                    discord_task=discord_task,
                    discord_global_keywords=global_keywords,
                    message=message,
                )
            except Exception as exc:
                _discord_log(
                    _task_tag(discord_task.get("discord_monitor_task_id")), "match_failed",
                    monitor_log_field("error_type", type(exc).__name__),
                )
                continue
            if discord_event is None:
                continue
            task_id = discord_event["discord_monitor_task_id"]
            _discord_log(
                _task_tag(task_id), "task_triggered",
                monitor_log_field("account", discord_account_id),
                monitor_log_field("server", discord_event.get("discord_guild_id")),
                monitor_log_field("channel", discord_event.get("discord_channel_name") or discord_event.get("discord_channel_id")),
                monitor_log_field("author", discord_event.get("discord_sender_display_name") or discord_event.get("discord_sender_id")),
                monitor_log_field("message_id", discord_event.get("discord_message_id")),
                monitor_log_field("content", discord_event.get("discord_text")),
                monitor_log_field("keywords", ", ".join(discord_event.get("discord_matched_keywords") or [])),
            )
            discord_monitor_store.add_discord_monitor_event(discord_event)
            try:
                await self._append_discord_monitor_chat_record(discord_task, discord_event)
            except Exception as exc:
                _discord_log(_task_tag(task_id), "record_failed", monitor_log_field("error_type", type(exc).__name__))
            await dispatch_discord_monitor_event(discord_event)


discord_monitor_service = DiscordMonitorService()
