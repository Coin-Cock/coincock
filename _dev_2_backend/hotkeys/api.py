"""快捷键保存、排序、销毁与独立任务触发。"""

from main_app.log_text import log_message
import asyncio
import copy
import json
import math
import re
import time
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from exchanges.utils import LogManager, dlog
from main_modules import module_strategy
from .store import HotkeyStore

router = APIRouter(prefix="/hotkeys")
store = HotkeyStore(Path(__file__).resolve().parents[1] / "data" / "hotkeys.json")
command_lock = asyncio.Lock()
last_trigger = {}
TASK_TYPES = {"chase", "limit_in_exchange", "twap", "break_even", "trail", "btd", "signal",
              "wick", "twbp", "cond", "strangle", "flip", "closeall", "alert", "controlprocess", "ladder"}


def fail(code, status=400):
    raise HTTPException(status_code=status, detail={"code": code})


def log_hotkey(tag, message):
    LogManager.instance().add_log(message, override_tag=tag)


class HotkeyConfig(BaseModel):
    name: str
    enabled: bool
    image: str = Field(default="", max_length=750000)
    hotkey: str | None = None
    type: Literal["page", "task"]
    page: str = ""
    task: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("invalid_name")
        return value

    @field_validator("hotkey")
    @classmethod
    def validate_hotkey(cls, value):
        if value and not re.fullmatch(r"(?:Alt|Shift|Ctrl\+Shift|Ctrl\+Alt)\+[0-9]", value):
            raise ValueError("invalid_hotkey")
        return value

    @field_validator("image")
    @classmethod
    def validate_image(cls, value):
        if value and not re.fullmatch(r"data:image/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=]+", value):
            raise ValueError("invalid_image")
        return value

    @model_validator(mode="after")
    def validate_command(self):
        if self.type == "page":
            if not self.page:
                raise ValueError("missing_page")
            self.task = None
        else:
            if not self.task or self.task.get("strategy_name") not in TASK_TYPES:
                raise ValueError("invalid_task")
            if not self.task.get("exchange") or not self.task.get("account"):
                raise ValueError("missing_account")
            if any(key.startswith("_") or key in {"parent_id", "requested_task_id", "requestedTaskId", "prereq_id", "hotkey_id"}
                   for key in self.task):
                raise ValueError("invalid_task_context")
            self.page = ""
        return self


class Order(BaseModel):
    ids: list[str]


class EnabledState(BaseModel):
    enabled: bool


class Trigger(BaseModel):
    cooldown: float = Field(ge=0, le=86400)


@router.get("")
async def list_hotkeys():
    return {"items": store.list()}


@router.put("/order")
async def reorder_hotkeys(payload: Order):
    async with command_lock:
        try:
            items = store.reorder(payload.ids)
        except ValueError:
            fail("invalid_order", 409)
        log_hotkey("HOTKEY", log_message('hotkeys_api.reorder_hotkeys_01') + ", ".join(payload.ids))
        return {"items": items}


@router.delete("")
async def clear_hotkeys():
    async with command_lock:
        store.clear()
        last_trigger.clear()
        log_hotkey("HOTKEY", log_message('hotkeys_api.clear_hotkeys_02'))
        dlog("SETTINGS", log_message('hotkeys_api.clear_hotkeys_01'))
        return {"destroyed": True}


async def save_config(payload, hotkey_id=None):
    async with command_lock:
        try:
            item, changed, displaced = store.save(payload.model_dump(), hotkey_id)
        except KeyError:
            fail("not_found", 404)
        if hotkey_id is None:
            log_hotkey("HOTKEY", log_message('hotkeys_api.save_config_03') + item["id"])
        fields = {**changed}
        if "image" in fields:
            fields["image"] = bool(fields["image"])
        log_hotkey("HOTKEY-" + item["id"], log_message('hotkeys_api.save_config_02') + json.dumps(fields, ensure_ascii=False))
        for previous in displaced:
            combination = previous["hotkey"].replace("+", " + ")
            log_hotkey("HOTKEY-" + previous["id"],
                 log_message('hotkeys_api.save_config_01', f"{combination}", f'{item["id"]}'))
        return {"item": item, "items": store.list()}


@router.post("")
async def create_hotkey(payload: HotkeyConfig):
    return await save_config(payload)


@router.put("/{hotkey_id}")
async def update_hotkey(hotkey_id: str, payload: HotkeyConfig):
    return await save_config(payload, hotkey_id)


@router.delete("/{hotkey_id}")
async def delete_hotkey(hotkey_id: str):
    async with command_lock:
        try:
            items = store.delete(hotkey_id)
        except KeyError:
            fail("not_found", 404)
        last_trigger.pop(hotkey_id, None)
        log_hotkey("HOTKEY-" + hotkey_id, log_message('hotkeys_api.delete_hotkey_01'))
        return {"deleted_id": hotkey_id, "items": items}


@router.patch("/{hotkey_id}/enabled")
async def set_hotkey_enabled(hotkey_id: str, payload: EnabledState):
    async with command_lock:
        try:
            item = store.set_enabled(hotkey_id, payload.enabled)
        except KeyError:
            fail("not_found", 404)
        log_hotkey("HOTKEY-" + hotkey_id, log_message('hotkeys_api.set_hotkey_enabled_03') + (log_message('hotkeys_api.set_hotkey_enabled_02') if item["enabled"] else log_message('hotkeys_api.set_hotkey_enabled_01')))
        return {"item": item}


@router.post("/{hotkey_id}/execute")
async def execute_hotkey(hotkey_id: str, payload: Trigger, background_tasks: BackgroundTasks):
    async with command_lock:
        item = next((row for row in store.list() if row["id"] == hotkey_id), None)
        if item is None:
            fail("not_found", 404)
        if not item["enabled"]:
            fail("disabled", 409)
        now = time.monotonic()
        if now - last_trigger.get(hotkey_id, -math.inf) < payload.cooldown:
            fail("cooldown", 429)
        if item["type"] == "task":
            params = copy.deepcopy(item["task"])
            params["hotkey_id"] = hotkey_id
            result = await module_strategy.execute_strategy(background_tasks, params)
        else:
            result = {"page": item["page"]}
        last_trigger[hotkey_id] = now
        log_hotkey("HOTKEY-" + hotkey_id, log_message('hotkeys_api.execute_hotkey_01'))
        return result
