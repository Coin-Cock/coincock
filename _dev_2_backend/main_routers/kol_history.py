import asyncio
import sqlite3
from datetime import datetime, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import Response
from fastapi.routing import APIRoute
from pydantic import BaseModel, Field, PositiveInt

from kol_history import performance
from kol_history.candles import load_chart
from kol_history.chart_sources import chart_previews
from kol_history.log import kol_label, kol_log, log_value
from kol_history.prices import fetch_latest_closes, last_closed_minute, resolve_pending_prices
from kol_history.store import KolHistoryStore
from main_app.log_text import log_message
from main_app.user_center_profile import MAX_AVATAR_BYTES, normalize_avatar


Platform = Literal["twitter", "telegram", "discord"]


class KolHistoryRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request):
            status = 500
            kol_id = request.path_params.get("kol_id", "")
            safe_id = kol_id if len(kol_id) == 5 and kol_id.isascii() and kol_id.isalnum() and kol_id.endswith("k") else ""
            try:
                response = await handler(request)
                status = response.status_code
                return response
            except HTTPException as exc:
                status = exc.status_code
                raise
            except RequestValidationError:
                status = 422
                raise
            finally:
                safe_id = getattr(request.state, "kol_id", safe_id)
                identity = "-"
                if safe_id and status not in {401, 403}:
                    alias = getattr(request.state, "kol_alias", None)
                    if alias is None:
                        alias = get_store().alias(safe_id) if status < 500 else ""
                    identity = kol_label(safe_id, alias)
                operation = log_message("kol_history.operation." + self.name)
                detail = getattr(request.state, "kol_detail", "")
                if status >= 400:
                    kol_log("operation_failed", operation, identity, status)
                else:
                    kol_log("operation", operation, identity, detail)

        return handle


router = APIRouter(prefix="/kol-history", route_class=KolHistoryRoute)
price_wake = asyncio.Event()
running_prices = {}


@lru_cache(maxsize=1)
def get_store():
    return KolHistoryStore(Path(__file__).resolve().parents[1] / "data" / "kol_history.sqlite3")


async def price_worker():
    price_wake.set()
    await resolve_pending_prices(get_store, price_wake, running_prices)


class ProfileUpdate(BaseModel):
    alias: str | None = Field(default=None, max_length=80)
    bio: str | None = Field(default=None, max_length=10000)


class Source(BaseModel):
    platform: Literal["twitter", "telegram"]
    tab: Literal["history", "past"]
    card_id: str = Field(min_length=1, max_length=180)
    record_id: str = Field(min_length=1, max_length=250)
    account_id: str = Field(default="", max_length=180)
    venue: str = Field(default="", max_length=180)


class Call(BaseModel):
    market: Literal["FUTURES", "SPOT", "PM"]
    action: Literal["OPEN", "CLOSE", "BUY", "SELL"]
    side: Literal["LONG", "SHORT", "YES", "NO", ""] = ""
    base: str = Field(default="", pattern=r"^[A-Z0-9]{0,20}$")
    quote: str = Field(default="", pattern=r"^[A-Z0-9]{0,20}$")
    token_id: str = Field(default="", pattern=r"^\d{0,80}$")
    prediction_provider: Literal["polymarket", "hyperliquid"] = "polymarket"
    identifier: str = Field(default="", max_length=2048)
    market_question: str = Field(default="", max_length=2048)
    strength: Literal["strong", "medium", "weak"]
    called_at: datetime
    source: Source | None = None


class ManualPrice(BaseModel):
    price: str = Field(pattern=r"^(?:\d{1,20}(?:\.\d{1,16})?|\.\d{1,16})$")
    expected_state: Literal["pending", "ready", "unavailable", "manual"]
    expected_price: str | None = Field(default=None, max_length=100)


class LatestPrices(BaseModel):
    call_ids: list[PositiveInt] = Field(min_length=1, max_length=20)
    minute: int | None = Field(default=None, ge=0, multiple_of=60_000)


def find_card(platform, card_id):
    if platform == "twitter":
        from twitter_monitor.twitter_monitor_store import twitter_monitor_store
        return twitter_monitor_store.get_twitter_monitor_card(card_id)
    if platform == "telegram":
        from telegram_monitor.telegram_monitor_store import telegram_monitor_store
        return next((card for card in telegram_monitor_store.list_telegram_monitor_cards()["private_chats"]
                     if card["telegram_card_id"] == card_id and not card.get("telegram_is_bot")), None)
    from discord_monitor.discord_monitor_store import discord_monitor_store
    card = discord_monitor_store.get_discord_monitor_card(card_id)
    return card if card and card["discord_card_type"] == "member" else None


def binding_detail(platform, card_id, card):
    card = card or {}
    name = (card.get(platform + "_card_nickname") or card.get(platform + "_card_name")
            or card.get(platform + "_object_name") or card_id)
    platform_name = {"twitter": "X", "telegram": "Telegram", "discord": "Discord"}[platform]
    return log_message("kol_history.detail_binding", platform_name, log_value(name))


@router.get("")
async def profiles():
    return get_store().profiles()


@router.post("")
async def create_profile(request: Request):
    kol_id = get_store().create_profile()
    request.state.kol_id = kol_id
    return {"id": kol_id}


@router.patch("/{kol_id}")
async def edit_profile(kol_id: str, body: ProfileUpdate, request: Request):
    fields = {key: value.strip() for key, value in body.model_dump(exclude_none=True).items()}
    try:
        get_store().update_profile(kol_id, fields)
    except KeyError as exc:
        raise HTTPException(404, "kol_not_found") from exc
    request.state.kol_detail = "".join(log_message("kol_history.detail_" + field, log_value(value))
                                       for field, value in fields.items())
    return {"status": "ok"}


@router.delete("/{kol_id}")
async def delete_profile(kol_id: str, request: Request):
    try:
        request.state.kol_alias = get_store().delete_profile(kol_id)
        performance.discard(kol_id)
    except KeyError as exc:
        raise HTTPException(404, "kol_not_found") from exc
    return {"status": "ok"}


@router.get("/{kol_id}/avatar")
async def get_avatar(kol_id: str):
    png = get_store().avatar(kol_id)
    if png is None:
        raise HTTPException(404, "avatar_not_found")
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.put("/{kol_id}/avatar")
async def upload_avatar(kol_id: str, avatar: UploadFile = File(...)):
    data = await avatar.read(MAX_AVATAR_BYTES + 1)
    try:
        if len(data) > MAX_AVATAR_BYTES:
            raise ValueError
        png = normalize_avatar(data)
    except (OSError, ValueError, SyntaxError) as exc:
        raise HTTPException(422, "avatar_invalid") from exc
    try:
        get_store().update_profile(kol_id, {"avatar": png})
    except KeyError as exc:
        raise HTTPException(404, "kol_not_found") from exc
    return {"status": "ok"}


@router.delete("/{kol_id}/avatar")
async def delete_avatar(kol_id: str):
    try:
        get_store().update_profile(kol_id, {"avatar": None})
    except KeyError as exc:
        raise HTTPException(404, "kol_not_found") from exc
    return {"status": "ok"}


@router.put("/{kol_id}/bindings/{platform}/{card_id}")
async def bind(kol_id: str, platform: Platform, card_id: str, request: Request):
    card = find_card(platform, card_id)
    if card is None:
        raise HTTPException(404, "card_not_found")
    try:
        get_store().bind(kol_id, platform, card_id)
    except KeyError as exc:
        raise HTTPException(404, "kol_not_found") from exc
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "card_already_bound") from exc
    request.state.kol_detail = binding_detail(platform, card_id, card)
    return get_store().profiles()


@router.delete("/{kol_id}/bindings/{platform}/{card_id}")
async def unbind(kol_id: str, platform: Platform, card_id: str, request: Request):
    card = find_card(platform, card_id)
    get_store().unbind(kol_id, platform, card_id)
    request.state.kol_detail = binding_detail(platform, card_id, card)
    return get_store().profiles()


class StatsSetting(BaseModel):
    scope: Literal["closed", "unclosed"]
    enabled: bool


@router.get("/{kol_id}/stats/scope")
def stats_scope(kol_id: str):
    try:
        return get_store().stats_scope(kol_id)
    except KeyError as exc:
        raise HTTPException(404, "kol_not_found") from exc


@router.put("/{kol_id}/stats/scope")
def save_stats_scope(kol_id: str, body: StatsSetting, request: Request):
    try:
        scope = get_store().stats_scope(kol_id, body.scope, body.enabled)
    except KeyError as exc:
        raise HTTPException(404, "kol_not_found") from exc
    request.state.kol_detail = log_message("kol_history.detail_stats", scope["closed"], scope["unclosed"])
    return scope


@router.post("/{kol_id}/stats")
async def refresh_stats(kol_id: str):
    scope = stats_scope(kol_id)
    store = get_store()
    result = await performance.calculate(store, kol_id, scope, kol_label(kol_id, store.alias(kol_id)))
    stats_scope(kol_id)
    return dict(token=performance.publish(kol_id, result), minute=result.minute, scope=scope, **result.summary)


def get_performance(kol_id, token):
    result = performance.snapshot(kol_id, token)
    if result is None:
        raise HTTPException(410, "stats_expired")
    return result


@router.get("/{kol_id}/stats/{token}")
async def stats_page(kol_id: str, token: str, sort: Literal["time", "roi"], descending: bool,
                     page: int = Query(1, ge=1), page_size: int = Query(10, ge=0, le=100000)):
    return get_performance(kol_id, token).page(page, page_size, sort, descending)


@router.get("/{kol_id}/stats/{token}/{call_id}/chart")
async def stats_chart(kol_id: str, token: str, call_id: int):
    result = get_performance(kol_id, token)
    if call_id not in result.rows:
        raise HTTPException(404, "call_not_found")
    row = result.rows[call_id]
    chart = await load_chart(row, result.minute)
    if chart["bars"]:
        chart["previews"] = await asyncio.to_thread(chart_previews, row)
    return chart


@router.get("/{kol_id}/calls")
async def calls(kol_id: str, page: int = Query(1, ge=1), page_size: int = Query(20, ge=0, le=100000),
                locate_id: int | None = Query(None, ge=1)):
    return get_store().calls(kol_id, page, page_size, locate_id)


@router.post("/{kol_id}/calls/latest-prices")
async def latest_prices(kol_id: str, body: LatestPrices, request: Request):
    latest_minute = last_closed_minute()
    minute = latest_minute if body.minute is None else body.minute
    if minute > latest_minute:
        raise HTTPException(422, "minute_not_closed")
    store = get_store()
    alias = store.alias(kol_id)
    request.state.kol_alias = alias
    rows = store.calls_for_latest_prices(kol_id, body.call_ids)
    prices = await fetch_latest_closes(rows, kol_label(kol_id, alias), minute) if rows else {}
    request.state.kol_detail = log_message(
        "kol_history.detail_latest_prices", sum(price is not None for price in prices.values()), len(rows),
    )
    return {"prices": prices, "minute": minute}


@router.post("/{kol_id}/calls")
async def create_call(kol_id: str, body: Call, request: Request):
    if body.called_at.utcoffset() is None or body.called_at > datetime.now(timezone.utc):
        raise HTTPException(422, "invalid_call_time")
    valid = {
        "FUTURES": body.action in {"OPEN", "CLOSE"} and body.side in {"LONG", "SHORT"},
        "SPOT": body.action in {"BUY", "SELL"} and not body.side,
        "PM": body.action in {"BUY", "SELL"} and body.side in {"YES", "NO"},
    }
    if body.market == "PM":
        instrument = body.token_id and body.identifier.strip() and body.market_question.strip()
    else:
        instrument = body.base and body.quote and body.base != body.quote
    if body.market == "PM" and body.prediction_provider == "hyperliquid":
        instrument = instrument and 100_000_000 <= int(body.token_id) < 101_000_000
    if not valid[body.market] or not instrument:
        raise HTTPException(422, "invalid_call")
    payload = body.model_dump(mode="json")
    payload["called_at"] = body.called_at.astimezone(timezone.utc).isoformat(timespec="seconds")
    try:
        call_id = get_store().add_call(kol_id, payload)
    except KeyError as exc:
        raise HTTPException(404, "kol_not_found") from exc
    except ValueError as exc:
        raise HTTPException(409, "source_unbound") from exc
    price_wake.set()
    asset = log_value(body.market_question) if body.market == "PM" else body.base + ("-" if body.market == "FUTURES" else "/") + body.quote
    action_key = (body.action + "_" + body.side).lower() if body.market == "FUTURES" else body.action.lower()
    direction = log_message("kol_history.direction." + action_key)
    if body.market == "PM":
        direction += "-" + body.side
    request.state.kol_detail = log_message(
        "kol_history.detail_call", call_id, asset, direction, payload["called_at"],
        log_message("kol_history.strength." + body.strength),
    )
    return {"id": call_id}


def delete_call_records(kol_id, call_id=None):
    deleted_ids = get_store().delete_calls(kol_id, call_id)
    if deleted_ids:
        performance.discard(kol_id)
    for deleted_id in deleted_ids:
        task = running_prices.get(deleted_id)
        if task:
            task.cancel()
    return len(deleted_ids)


@router.delete("/{kol_id}/calls")
async def delete_all_calls(kol_id: str, request: Request):
    count = delete_call_records(kol_id)
    request.state.kol_detail = log_message("kol_history.detail_deleted_calls", count)
    return {"deleted": count}


@router.delete("/{kol_id}/calls/{call_id}")
async def delete_call(kol_id: str, call_id: int, request: Request):
    if not delete_call_records(kol_id, call_id):
        raise HTTPException(404, "call_not_found")
    request.state.kol_detail = log_message("kol_history.detail_deleted_call", call_id)
    return {"deleted": 1}


@router.put("/{kol_id}/calls/{call_id}/price")
async def update_price(kol_id: str, call_id: int, body: ManualPrice, request: Request):
    try:
        price, is_prediction = get_store().set_manual_price(
            kol_id, call_id, body.expected_state, body.expected_price, Decimal(body.price),
        )
    except KeyError as exc:
        raise HTTPException(404, "call_not_found") from exc
    except ValueError as exc:
        detail = str(exc)
        raise HTTPException(409 if detail == "price_changed" else 422, detail) from exc
    task = running_prices.get(call_id)
    if task:
        task.cancel()
    display_price = body.price + "¢" if is_prediction else price["price"]
    request.state.kol_detail = log_message("kol_history.detail_manual_price", call_id, display_price)
    return price
