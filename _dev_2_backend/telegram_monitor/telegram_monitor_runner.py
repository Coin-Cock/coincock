"""Telethon runner for one Telegram account."""

from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable, Dict, Optional

from telethon import TelegramClient, events

from main_app.log_text import log_message
from main_app.social_monitor_log_text import monitor_log_entry, monitor_log_field
from telegram_monitor.telegram_monitor_log import telegram_monitor_log
from telegram_monitor.telegram_monitor_paths import build_telegram_monitor_session_path


TelegramMonitorEventCallback = Callable[[str, Any], Awaitable[None]]


def build_telegram_monitor_proxy(proxy_payload: Dict[str, Any] | None) -> Any:
    if not isinstance(proxy_payload, dict):
        return None
    if not proxy_payload.get("enabled"):
        return None
    proxy_host = str(proxy_payload.get("host") or "").strip()
    try:
        proxy_port = int(proxy_payload.get("port") or 0)
    except (TypeError, ValueError):
        proxy_port = 0
    if not proxy_host or proxy_port <= 0:
        return None
    proxy_type = str(proxy_payload.get("type") or "socks5").strip().lower()
    return (proxy_type, proxy_host, proxy_port)


class TelegramMonitorAccountRunner:
    def __init__(
        self,
        *,
        telegram_account: Dict[str, Any],
        telegram_api_hash: str,
        telegram_event_callback: TelegramMonitorEventCallback,
    ) -> None:
        self.telegram_account = dict(telegram_account or {})
        self.telegram_api_hash = str(telegram_api_hash or "")
        self.telegram_event_callback = telegram_event_callback
        self.telegram_account_id = str(self.telegram_account.get("telegram_account_id") or "").strip()
        self.telegram_client: Optional[TelegramClient] = None
        self.telegram_wait_task: Optional[asyncio.Task] = None
        self.telegram_status = "stopped"
        self.telegram_error = ""

    def _log_connection(self, action: str, *details: str) -> None:
        telegram_monitor_log("TG-CONNECTION", monitor_log_entry(
            log_message(f"social_monitor.{action}"),
            monitor_log_field("account", self.telegram_account_id),
            *details, prefix="TG",
        ))

    def build_telegram_status_snapshot(self) -> Dict[str, Any]:
        return {
            "telegram_account_id": self.telegram_account_id,
            "status": self.telegram_status,
            "error": self.telegram_error,
            "connected": bool(self.telegram_client and self.telegram_client.is_connected()),
        }

    async def start_telegram_runner(self) -> Dict[str, Any]:
        if self.telegram_status == "running" and self.telegram_client and self.telegram_client.is_connected():
            return self.build_telegram_status_snapshot()

        self.telegram_status = "starting"
        self.telegram_error = ""
        telegram_client = None
        try:
            session_path = build_telegram_monitor_session_path(self.telegram_account_id)
            telegram_client = TelegramClient(
                session_path,
                int(self.telegram_account.get("api_id") or 0),
                self.telegram_api_hash,
                proxy=build_telegram_monitor_proxy(self.telegram_account.get("proxy")),
            )

            @telegram_client.on(events.NewMessage(incoming=True))
            async def telegram_new_message_handler(event: Any) -> None:
                await self.telegram_event_callback(self.telegram_account_id, event)

            await telegram_client.connect()
            if not await telegram_client.is_user_authorized():
                self.telegram_status = "unauthorized"
                self.telegram_error = "telegram_account_unauthorized"
                await telegram_client.disconnect()
                self._log_connection("connection_failed", log_message("social_monitor.authorization_required"))
                return self.build_telegram_status_snapshot()
            self.telegram_client = telegram_client
            self.telegram_status = "running"
            self._log_connection("connection_ready")
            self.telegram_wait_task = asyncio.create_task(self._wait_telegram_disconnected())
            return self.build_telegram_status_snapshot()
        except asyncio.CancelledError:
            if telegram_client is not None:
                await telegram_client.disconnect()
            raise
        except Exception as exc:
            self.telegram_status = "failed"
            self.telegram_error = str(exc)
            self._log_connection("connection_failed", monitor_log_field("error_type", type(exc).__name__))
            if telegram_client is not None:
                try:
                    await telegram_client.disconnect()
                except Exception:
                    pass
            return self.build_telegram_status_snapshot()

    async def _wait_telegram_disconnected(self) -> None:
        error_type = ""
        try:
            if self.telegram_client:
                await self.telegram_client.disconnected
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            self.telegram_error = str(exc)
            error_type = type(exc).__name__
        finally:
            if self.telegram_status == "running":
                self.telegram_status = "stopped"
                self._log_connection(
                    "connection_disconnected",
                    monitor_log_field("error_type", error_type) if error_type else "",
                )

    async def stop_telegram_runner(self) -> Dict[str, Any]:
        had_client = self.telegram_client is not None
        self.telegram_status = "stopping"
        if self.telegram_client:
            try:
                await self.telegram_client.disconnect()
            except Exception as exc:
                self.telegram_error = str(exc)
        if self.telegram_wait_task and not self.telegram_wait_task.done():
            self.telegram_wait_task.cancel()
            try:
                await self.telegram_wait_task
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                self.telegram_error = str(exc)
        self.telegram_client = None
        self.telegram_wait_task = None
        if self.telegram_status != "failed":
            self.telegram_status = "stopped"
        if had_client:
            self._log_connection("connection_stopped")
        return self.build_telegram_status_snapshot()
