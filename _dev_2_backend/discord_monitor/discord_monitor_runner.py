"""discord.py runner for one configured Discord Bot account."""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable, Dict, Optional

import discord

from discord_monitor.discord_monitor_log import discord_monitor_log
from main_app.log_text import log_message
from main_app.social_monitor_log_text import monitor_log_entry, monitor_log_field

DiscordMonitorMessageCallback = Callable[[str, discord.Message], Awaitable[None]]


def build_discord_monitor_intents(*, enable_members_intent: bool = False) -> discord.Intents:
    intents = discord.Intents.none()
    intents.guilds = True
    intents.messages = True
    intents.message_content = True
    intents.members = bool(enable_members_intent)
    return intents


def build_discord_monitor_client(
    *,
    proxy_url: str = "",
    enable_members_intent: bool = False,
    message_callback: Optional[DiscordMonitorMessageCallback] = None,
    discord_account_id: str = "",
) -> discord.Client:
    client = discord.Client(
        intents=build_discord_monitor_intents(enable_members_intent=enable_members_intent),
        proxy=str(proxy_url or "").strip() or None,
        chunk_guilds_at_startup=False,
    )
    if message_callback is not None:
        @client.event
        async def on_message(message: discord.Message) -> None:
            if client.user is not None and message.author.id == client.user.id:
                return
            await message_callback(discord_account_id, message)
    return client


class DiscordMonitorAccountRunner:
    def __init__(
        self,
        *,
        discord_account: Dict[str, Any],
        bot_token: str,
        discord_message_callback: DiscordMonitorMessageCallback,
    ) -> None:
        self.discord_account = dict(discord_account or {})
        self.bot_token = str(bot_token or "")
        self.discord_message_callback = discord_message_callback
        self.discord_account_id = str(self.discord_account.get("discord_account_id") or "").strip()
        self.discord_client: Optional[discord.Client] = None
        self.discord_start_task: Optional[asyncio.Task] = None
        self.discord_ready_task: Optional[asyncio.Task] = None
        self.discord_message_tasks: set[asyncio.Task] = set()
        self.discord_status = "stopped"
        self.discord_error = ""
        self.discord_has_reached_ready = False

    def _log_connection(self, action: str, *details: str) -> None:
        discord_monitor_log("DISCORD-CONNECTION", monitor_log_entry(
            log_message(f"social_monitor.{action}"),
            monitor_log_field("account", self.discord_account_id),
            *details, prefix="DC",
        ))

    def _identity_snapshot(self) -> Dict[str, Any]:
        user = self.discord_client.user if self.discord_client else None
        return {
            "bot_user_id": int(user.id) if user is not None else None,
            "bot_username": str(getattr(user, "name", "") or ""),
            "bot_display_name": str(
                getattr(user, "global_name", "") or getattr(user, "display_name", "") or getattr(user, "name", "") or ""
            ),
        }

    def _client_is_ready(self) -> bool:
        return bool(
            self.discord_client
            and not self.discord_client.is_closed()
            and self.discord_client.is_ready()
        )

    def _refresh_discord_status_from_client(self) -> None:
        if self.discord_status not in {"starting", "running", "reconnecting"}:
            return
        if self._client_is_ready():
            self.discord_has_reached_ready = True
            self.discord_status = "running"
            return
        if self.discord_client is not None and not self.discord_client.is_closed():
            self.discord_status = "reconnecting" if self.discord_has_reached_ready else "starting"

    def _register_discord_lifecycle_handlers(self, client: discord.Client) -> None:
        @client.event
        async def on_ready() -> None:
            if self.discord_status not in {"stopping", "stopped", "failed"}:
                self.discord_has_reached_ready = True
                self.discord_status = "running"
                self.discord_error = ""
                self._log_connection("connection_ready")

        @client.event
        async def on_disconnect() -> None:
            if self.discord_status in {"starting", "running", "reconnecting"} and not client.is_closed():
                if self.discord_status == "running":
                    self._log_connection("connection_disconnected")
                self.discord_status = "reconnecting" if self.discord_has_reached_ready else "starting"

        @client.event
        async def on_resumed() -> None:
            if self.discord_status not in {"stopping", "stopped", "failed"}:
                self.discord_has_reached_ready = True
                self.discord_status = "running"
                self.discord_error = ""
                self._log_connection("connection_resumed")

    def build_discord_status_snapshot(self) -> Dict[str, Any]:
        self._refresh_discord_status_from_client()
        return {
            "discord_account_id": self.discord_account_id,
            "status": self.discord_status,
            "error": self.discord_error,
            "connected": self._client_is_ready(),
            **self._identity_snapshot(),
        }

    def _handle_start_done(self, task: asyncio.Task) -> None:
        if task.cancelled():
            return
        try:
            task.result()
        except Exception as exc:
            self.discord_error = str(exc)
            if self.discord_status not in {"stopping", "stopped"}:
                self.discord_status = "failed"
                self._log_connection("connection_failed", monitor_log_field("error_type", type(exc).__name__))
            if self.discord_ready_task and not self.discord_ready_task.done():
                self.discord_ready_task.cancel()
        else:
            if self.discord_status not in {"stopping", "stopped", "failed"}:
                self.discord_status = "stopped"

    def _handle_ready_done(self, task: asyncio.Task) -> None:
        if task.cancelled():
            return
        try:
            task.result()
        except Exception:
            return
        if self.discord_status in {"starting", "reconnecting"}:
            self.discord_has_reached_ready = True
            self.discord_status = "running"

    async def _handle_discord_message(self, account_id: str, message: discord.Message) -> None:
        if self.discord_status in {"stopping", "stopped"}:
            return
        task = asyncio.current_task()
        self.discord_message_tasks.add(task)
        try:
            await self.discord_message_callback(account_id, message)
        finally:
            self.discord_message_tasks.discard(task)

    async def start_discord_runner(self) -> Dict[str, Any]:
        if self.discord_client is not None and not self.discord_client.is_closed() and self.discord_status in {"starting", "running", "reconnecting"}:
            return self.build_discord_status_snapshot()
        if not self.bot_token:
            self.discord_status = "failed"
            self.discord_error = "discord_bot_token_required"
            self._log_connection("connection_failed", log_message("social_monitor.authorization_required"))
            return self.build_discord_status_snapshot()

        self.discord_status = "starting"
        self.discord_error = ""
        self.discord_has_reached_ready = False
        try:
            client = build_discord_monitor_client(
                proxy_url=str(self.discord_account.get("proxy_url") or ""),
                enable_members_intent=self.discord_account["enable_members_intent"],
                message_callback=self._handle_discord_message,
                discord_account_id=self.discord_account_id,
            )
        except Exception as exc:
            self.discord_status = "failed"
            self.discord_error = str(exc)
            self._log_connection("connection_failed", monitor_log_field("error_type", type(exc).__name__))
            return self.build_discord_status_snapshot()
        self.discord_client = client
        self._register_discord_lifecycle_handlers(client)
        self.discord_start_task = asyncio.create_task(client.start(self.bot_token, reconnect=True))
        self.discord_start_task.add_done_callback(self._handle_start_done)
        self.discord_ready_task = asyncio.create_task(client.wait_until_ready())
        self.discord_ready_task.add_done_callback(self._handle_ready_done)
        done, _ = await asyncio.wait(
            {self.discord_start_task, self.discord_ready_task},
            timeout=15.0,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if self.discord_ready_task in done and self._client_is_ready():
            self.discord_has_reached_ready = True
            self.discord_status = "running"
        elif self.discord_start_task in done:
            try:
                self.discord_start_task.result()
            except Exception as exc:
                self.discord_status = "failed"
                self.discord_error = str(exc)
                await client.close()
        return self.build_discord_status_snapshot()

    async def stop_discord_runner(self) -> Dict[str, Any]:
        had_client = self.discord_client is not None
        self.discord_status = "stopping"
        pending_messages = self.discord_message_tasks - {asyncio.current_task()}
        for task in pending_messages:
            task.cancel()
        await asyncio.gather(*pending_messages, return_exceptions=True)
        if self.discord_ready_task and not self.discord_ready_task.done():
            self.discord_ready_task.cancel()
            try:
                await self.discord_ready_task
            except asyncio.CancelledError:
                pass
            except Exception:
                pass
        if self.discord_client and not self.discord_client.is_closed():
            try:
                await self.discord_client.close()
            except Exception as exc:
                self.discord_error = str(exc)
        if self.discord_start_task and not self.discord_start_task.done():
            try:
                await asyncio.wait_for(self.discord_start_task, timeout=5.0)
            except (asyncio.CancelledError, asyncio.TimeoutError):
                self.discord_start_task.cancel()
            except Exception:
                pass
        self.discord_client = None
        self.discord_start_task = None
        self.discord_ready_task = None
        self.discord_has_reached_ready = False
        if self.discord_status != "failed":
            self.discord_status = "stopped"
        if had_client:
            self._log_connection("connection_stopped")
        return self.build_discord_status_snapshot()
