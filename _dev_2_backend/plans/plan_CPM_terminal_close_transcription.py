from __future__ import annotations

import uuid
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from main_modules import module_plan_draft
from plans.PlanTray import (
    TRAY_KIND_CPM_ALERT,
    TRAY_KIND_CPM_CLOSE,
    TRAY_KIND_GC,
    TRAY_PLAN_STATE_KEY,
    ensure_tray,
    export_plan_trays_to_plan_state,
)


SOURCE_TYPE_CPM = "CPM"
SOURCE_TYPE_GC = "GC"
CPM_TASK_TRAY_START_INDEX = 101
GC_TASK_TRAY_START_INDEX = 1
ALERT_TRAY_START_INDEX = 1
TERMINAL_STATUSES = {"COMPLETED", "CANCELLED", "FAILED", "PARTIAL"}
PM_MARKET_TYPES = {"PM", "PREDICTION_MARKET", "POLYMARKET"}
IGNORED_STRATEGIES = {"alert", "pm_alert", "controlprocess", "flip", "pm_flip"}
TERMINAL_CLOSE_STATE_KEY = "terminalCloseTranscription"

IDENTITY_FIELDS = [
    "exchange",
    "account",
    "account_desc",
    "providerId",
    "provider_id",
    "symbol",
    "quoteCurrency",
    "quote_currency",
    "base",
    "baseAsset",
    "base_asset",
    "quote",
    "quoteAsset",
    "quote_asset",
    "coin",
    "marketType",
    "market_type",
    "feedMode",
    "feed_mode",
    "marketFeedMode",
    "market_feed_mode",
    "hyperliquidDexType",
    "hyperliquid_dex_type",
    "eventIdentifier",
    "event_identifier",
    "originalEventIdentifier",
    "original_event_identifier",
    "selectedTokenId",
    "selected_token_id",
    "tokenId",
    "token_id",
    "rawAssetId",
    "raw_asset_id",
    "identifierMode",
    "identifier_mode",
    "outcomeSide",
    "outcome_side",
    "market_label_display",
    "marketLabelDisplay",
    "market_group_label",
    "marketGroupLabel",
    "market_option_label",
    "marketOptionLabel",
    "market_alias_label",
    "marketAliasLabel",
    "outcome_label_display",
    "outcomeLabelDisplay",
    "outcome_label_raw",
    "outcomeLabelRaw",
    "market_slug",
    "marketSlug",
    "conditionId",
    "condition_id",
    "marketId",
    "market_id",
    "host",
    "chainId",
    "chain_id",
    "signatureType",
    "signature_type",
]


@dataclass(frozen=True)
class FilledAmount:
    value: Decimal
    text: str


@dataclass(frozen=True)
class TranscriptionEntry:
    task: Dict[str, Any]
    strategy_name: str
    market_type: str
    source_direction: str
    filled_qty: FilledAmount
    slot_index: int
    tray_index: int


def _normalize_text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_upper(value: Any) -> str:
    return _normalize_text(value).upper()


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "on"}
    return bool(value)


def _to_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    try:
        return int(value)
    except Exception:
        return default


def _to_positive_amount(value: Any) -> Optional[FilledAmount]:
    text = _normalize_text(value)
    if not text:
        return None
    try:
        parsed = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    if parsed <= Decimal("0"):
        return None
    return FilledAmount(value=parsed, text=text)


def _get_params(task: Dict[str, Any]) -> Dict[str, Any]:
    params = task.get("params")
    return params if isinstance(params, dict) else {}


def _get_stats(task: Dict[str, Any]) -> Dict[str, Any]:
    stats = task.get("realtime_stats")
    return stats if isinstance(stats, dict) else {}


def _pick_stat_amount(task: Dict[str, Any], field: str) -> Optional[FilledAmount]:
    return _to_positive_amount(_get_stats(task).get(field))


def _get_strategy_name(task: Dict[str, Any]) -> str:
    params = _get_params(task)
    return _normalize_text(task.get("strategy_name") or params.get("strategy_name")).lower()


def _is_prediction_market_task(task: Dict[str, Any]) -> bool:
    params = _get_params(task)
    market_type = _normalize_upper(
        params.get("marketType")
        or params.get("market_type")
        or task.get("marketType")
        or task.get("market_type")
    )
    if market_type in PM_MARKET_TYPES:
        return True
    for field in ("selectedTokenId", "selected_token_id", "tokenId", "token_id"):
        if params.get(field) or task.get(field):
            return True
    return False


def _resolve_market_type(task: Dict[str, Any]) -> str:
    if _is_prediction_market_task(task):
        return "PM"
    params = _get_params(task)
    market_type = _normalize_upper(
        params.get("marketType")
        or params.get("market_type")
        or task.get("marketType")
        or task.get("market_type")
    )
    if market_type == "SPOT":
        return "SPOT"
    if market_type in PM_MARKET_TYPES:
        return "PM"
    return "FUTURES"


def _normalize_direction(value: Any, market_type: str) -> str:
    direction = _normalize_upper(value)
    if market_type in {"SPOT", "PM"}:
        return direction if direction in {"BUY", "SELL"} else ""
    return direction if direction in {"OPEN_LONG", "OPEN_SHORT", "CLOSE_LONG", "CLOSE_SHORT"} else ""


def _is_opening_or_buying(direction: str, market_type: str) -> bool:
    if market_type in {"SPOT", "PM"}:
        return direction == "BUY"
    return direction in {"OPEN_LONG", "OPEN_SHORT"}


def _resolve_wick_single_s2_entry_direction(task: Dict[str, Any], market_type: str) -> str:
    params = _get_params(task)
    if not _as_bool(params.get("s2_enable")):
        return ""
    if _as_bool(params.get("s1_enable")):
        return ""
    if _as_bool(params.get("s1_rb_enable")):
        return ""
    if _as_bool(params.get("s2_rb_enable")):
        return ""

    scenario = "PUMP" if _normalize_upper(params.get("scenario")) == "PUMP" else "DIP"
    if market_type in {"SPOT", "PM"}:
        return "SELL" if scenario == "PUMP" else "BUY"
    return "OPEN_SHORT" if scenario == "PUMP" else "OPEN_LONG"


def _resolve_strangle_filled_side(task: Dict[str, Any]) -> str:
    stats = _get_stats(task)
    direct_side = _normalize_upper(stats.get("actual_filled_side") or stats.get("first_filled_side"))
    if direct_side in {"LONG", "SHORT"}:
        return direct_side

    long_qty = _pick_stat_amount(task, "long_filled_qty")
    short_qty = _pick_stat_amount(task, "short_filled_qty")
    if long_qty and not short_qty:
        return "LONG"
    if short_qty and not long_qty:
        return "SHORT"
    return ""


def _resolve_strangle_direction(task: Dict[str, Any]) -> str:
    params = _get_params(task)
    if not _as_bool(params.get("strangleOCO")):
        return ""
    filled_side = _resolve_strangle_filled_side(task)
    if filled_side == "LONG":
        return "OPEN_LONG"
    if filled_side == "SHORT":
        return "OPEN_SHORT"
    return ""


def _resolve_single_leg_direction(
    task: Dict[str, Any],
    market_type: str,
    source_plan: Dict[str, Any],
) -> str:
    params = _get_params(task)
    stats = _get_stats(task)
    direct = _normalize_direction(
        stats.get("actual_filled_direction")
        or stats.get("filled_direction")
        or params.get("actual_filled_direction")
        or params.get("filled_direction")
        or params.get("direction"),
        market_type,
    )
    if direct:
        return direct

    side = _normalize_upper(params.get("side") or params.get("futuresSide") or task.get("side"))
    if market_type in {"SPOT", "PM"}:
        if side in {"BUY", "SELL"}:
            return side
        if _normalize_upper(source_plan.get("params", {}).get("cpmMode")) == "OPEN":
            return "BUY"
        return ""

    action = _normalize_upper(params.get("action") or params.get("futuresAction") or task.get("action"))
    if action == "OPEN":
        if side == "BUY":
            return "OPEN_LONG"
        if side == "SELL":
            return "OPEN_SHORT"
    if action == "CLOSE":
        if side == "SELL":
            return "CLOSE_LONG"
        if side == "BUY":
            return "CLOSE_SHORT"

    parent_params = source_plan.get("params") if isinstance(source_plan.get("params"), dict) else {}
    parent_direction = _normalize_direction(parent_params.get("direction"), "FUTURES")
    if _normalize_upper(parent_params.get("cpmMode")) == "OPEN" and parent_direction:
        return parent_direction
    return ""


def _resolve_transcribable_task(
    *,
    task: Optional[Dict[str, Any]],
    source_plan: Dict[str, Any],
    source_type: str,
    slot_index: int,
    tray_index: int,
) -> Optional[TranscriptionEntry]:
    if not isinstance(task, dict) or task.get("isPlaceholder"):
        return None
    strategy_name = _get_strategy_name(task)
    if strategy_name in IGNORED_STRATEGIES:
        return None

    market_type = _resolve_market_type(task)
    direction = ""
    filled_qty: Optional[FilledAmount] = None

    if strategy_name in {"wick", "pm_wick"}:
        direction = _resolve_wick_single_s2_entry_direction(task, market_type)
        if not direction:
            return None
        filled_qty = _pick_stat_amount(task, "s2_filled_qty")
    elif strategy_name == "strangle":
        direction = _resolve_strangle_direction(task)
        if not direction:
            return None
        filled_side = _resolve_strangle_filled_side(task)
        filled_qty = _pick_stat_amount(task, "short_filled_qty" if filled_side == "SHORT" else "long_filled_qty")
    else:
        direction = _resolve_single_leg_direction(task, market_type, source_plan)
        filled_qty = _pick_stat_amount(task, "filled_qty")

    if not filled_qty or not _is_opening_or_buying(direction, market_type):
        return None
    if source_type == SOURCE_TYPE_CPM and _normalize_upper(source_plan.get("params", {}).get("cpmMode")) != "OPEN":
        return None

    return TranscriptionEntry(
        task=task,
        strategy_name=strategy_name,
        market_type=market_type,
        source_direction=direction,
        filled_qty=filled_qty,
        slot_index=slot_index,
        tray_index=tray_index,
    )


def _resolve_source_type(source_plan: Dict[str, Any]) -> str:
    strategy_name = _normalize_text(source_plan.get("strategy_name"))
    if strategy_name == "plan_both_CPM":
        return SOURCE_TYPE_CPM
    if strategy_name == "plan_both_gc":
        return SOURCE_TYPE_GC
    return ""


def _is_terminal_plan(source_plan: Dict[str, Any]) -> bool:
    return _normalize_upper(source_plan.get("status")) in TERMINAL_STATUSES


def _source_tray_start_index(source_type: str) -> int:
    return CPM_TASK_TRAY_START_INDEX if source_type == SOURCE_TYPE_CPM else GC_TASK_TRAY_START_INDEX


def _is_skipped_source_slot(slot: Dict[str, Any], source_type: str) -> bool:
    if source_type != SOURCE_TYPE_CPM:
        return False
    return _to_int(slot.get("index"), -1) == 0 or _normalize_upper(slot.get("role")) == "ALERT_GROUP"


def _normalize_source_slots(source_plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    plan_state = source_plan.get("plan_state")
    slots = plan_state.get("slots") if isinstance(plan_state, dict) else []
    result: List[Dict[str, Any]] = []
    if not isinstance(slots, list):
        return result
    for raw_slot in slots:
        if not isinstance(raw_slot, dict):
            continue
        slot_index = _to_int(raw_slot.get("index"), None)
        if slot_index is None:
            continue
        slot = dict(raw_slot)
        slot["index"] = slot_index
        result.append(slot)
    result.sort(key=lambda item: item.get("index", 0))
    return result


def _visible_source_trays(source_plan: Dict[str, Any], slot_index: int) -> List[Dict[str, Any]]:
    plan_state = source_plan.get("plan_state")
    trays = plan_state.get(TRAY_PLAN_STATE_KEY) if isinstance(plan_state, dict) else []
    result: List[Dict[str, Any]] = []
    if not isinstance(trays, list):
        return result
    for raw_tray in trays:
        if not isinstance(raw_tray, dict):
            continue
        if _to_int(raw_tray.get("s"), None) != slot_index:
            continue
        if _normalize_upper(raw_tray.get("st")) == "D":
            continue
        task_index = _to_int(raw_tray.get("i"), None)
        if task_index is None:
            continue
        tray = dict(raw_tray)
        tray["i"] = task_index
        result.append(tray)
    result.sort(key=lambda item: (item.get("i", 0), _normalize_text(item.get("k"))))
    return result


def _build_transcription(
    *,
    tasks_db: Dict[str, Dict[str, Any]],
    source_plan_id: str,
) -> Dict[str, Any]:
    source_plan = tasks_db.get(source_plan_id)
    if not isinstance(source_plan, dict):
        raise HTTPException(status_code=404, detail="PLAN_NOT_FOUND")

    source_type = _resolve_source_type(source_plan)
    if source_type not in {SOURCE_TYPE_CPM, SOURCE_TYPE_GC}:
        return {"canTranscribe": False, "entries": [], "slots": [], "sourceType": source_type}
    if not _is_terminal_plan(source_plan):
        return {"canTranscribe": False, "entries": [], "slots": [], "sourceType": source_type}
    if source_type == SOURCE_TYPE_CPM and _normalize_upper(source_plan.get("params", {}).get("cpmMode")) != "OPEN":
        return {"canTranscribe": False, "entries": [], "slots": [], "sourceType": source_type}

    entries: List[TranscriptionEntry] = []
    output_slots: List[Dict[str, Any]] = []
    for source_slot in _normalize_source_slots(source_plan):
        if _is_skipped_source_slot(source_slot, source_type):
            continue
        slot_index = int(source_slot["index"])
        slot_record = {
            "index": slot_index,
            "title": _normalize_text(source_slot.get("title")),
            "trays": [],
        }
        trays = _visible_source_trays(source_plan, slot_index)
        if not trays:
            trays = [{"i": _source_tray_start_index(source_type), "t": None}]

        for tray in trays:
            tray_index = _to_int(tray.get("i"), _source_tray_start_index(source_type)) or _source_tray_start_index(source_type)
            child_id = _normalize_text(tray.get("t"))
            child_task = tasks_db.get(child_id) if child_id else None
            entry = _resolve_transcribable_task(
                task=child_task,
                source_plan=source_plan,
                source_type=source_type,
                slot_index=slot_index,
                tray_index=tray_index,
            )
            if entry:
                entries.append(entry)
            slot_record["trays"].append({"trayIndex": tray_index, "entry": entry})
        output_slots.append(slot_record)

    return {
        "canTranscribe": bool(entries),
        "entries": entries,
        "slots": output_slots,
        "sourceType": source_type,
    }


def build_transcription_summary(tasks_db: Dict[str, Dict[str, Any]], source_plan_id: str) -> Dict[str, Any]:
    transcription = _build_transcription(tasks_db=tasks_db, source_plan_id=source_plan_id)
    return {
        "canTranscribe": bool(transcription.get("canTranscribe")),
        "entryCount": len(transcription.get("entries") or []),
        "sourceType": transcription.get("sourceType") or "",
    }


def finalize_terminal_close_transcription_flags(
    tasks_db: Dict[str, Dict[str, Any]], plan_id: str,
) -> None:
    task = tasks_db[plan_id]
    if _resolve_source_type(task) not in {SOURCE_TYPE_CPM, SOURCE_TYPE_GC}:
        return
    task["plan_state"][TERMINAL_CLOSE_STATE_KEY] = build_transcription_summary(tasks_db, plan_id)


def _resolve_quote_currency(transcription: Dict[str, Any], source_plan: Dict[str, Any]) -> str:
    candidates: List[Any] = []
    for entry in transcription.get("entries") or []:
        params = _get_params(entry.task)
        candidates.extend([params.get("quoteCurrency"), params.get("quote_currency")])
        symbol = _normalize_text(params.get("symbol") or entry.task.get("symbol"))
        if "/" in symbol:
            candidates.append(symbol.split("/")[-1])
        if "-" in symbol:
            candidates.append(symbol.split("-")[-1])
    source_params = source_plan.get("params") if isinstance(source_plan.get("params"), dict) else {}
    candidates.extend([source_params.get("quoteCurrency"), source_params.get("quote_currency")])
    for candidate in candidates:
        normalized = _normalize_upper(candidate)
        if normalized:
            return normalized
    return "USDT"


def _close_target_for_direction(direction: str, market_type: str) -> Dict[str, str]:
    if market_type in {"SPOT", "PM"}:
        return {"side": "SELL", "action": "", "closeSide": "", "cpmDirection": "OPEN_LONG"}
    if direction == "OPEN_SHORT":
        return {"side": "BUY", "action": "CLOSE", "closeSide": "SHORT", "cpmDirection": "OPEN_SHORT"}
    return {"side": "SELL", "action": "CLOSE", "closeSide": "LONG", "cpmDirection": "OPEN_LONG"}


def _copy_trading_identity(task: Dict[str, Any]) -> Dict[str, Any]:
    params = _get_params(task)
    identity: Dict[str, Any] = {}
    for field in IDENTITY_FIELDS:
        value = params.get(field, task.get(field))
        if value not in (None, ""):
            identity[field] = value
    return identity


def _position_group_key(entry: TranscriptionEntry) -> tuple:
    identity = _copy_trading_identity(entry.task)
    if entry.market_type == "PM":
        instrument = _normalize_text(identity.get("selectedTokenId") or identity.get("selected_token_id")
                                     or identity.get("tokenId") or identity.get("token_id"))
    else:
        instrument = _normalize_upper(identity.get("symbol"))
    exchange = _normalize_text(identity.get("exchange")).lower()
    return (instrument, entry.source_direction, entry.market_type, exchange,
            _normalize_text(identity.get("hyperliquidDexType") or identity.get("hyperliquid_dex_type")))


def _group_transcription_entries(transcription: Dict[str, Any]) -> Dict[tuple, List[TranscriptionEntry]]:
    groups: Dict[tuple, List[TranscriptionEntry]] = {}
    for entry in transcription["entries"]:
        key = _position_group_key(entry)
        # 缺少品种或交易所时，不将无法确定身份的仓位合并。
        if not key[0] or not key[3]:
            key += (entry.slot_index, entry.tray_index)
        groups.setdefault(key, []).append(entry)
    return groups


def preview_terminal_close_transcription(*, tasks_db: Dict[str, Dict[str, Any]], source_plan_id: str) -> Dict[str, Any]:
    transcription = _build_transcription(tasks_db=tasks_db, source_plan_id=source_plan_id)
    return {"hasMergeableGroups": any(len(group) > 1 for group in _group_transcription_entries(transcription).values())}


def _prepare_target_transcription(transcription: Dict[str, Any], target_plan_type: str, merge_positions: bool) -> Dict[str, Any]:
    entries_by_position = {}
    for group in _group_transcription_entries(transcription).values():
        if merge_positions and len(group) > 1:
            amount = sum((entry.filled_qty.value for entry in group), Decimal("0"))
            first = replace(group[0], filled_qty=FilledAmount(value=amount, text=format(amount, "f")))
            entries_by_position[(first.slot_index, first.tray_index)] = first
        else:
            for entry in group:
                entries_by_position[(entry.slot_index, entry.tray_index)] = entry
    target_start = CPM_TASK_TRAY_START_INDEX if target_plan_type == SOURCE_TYPE_CPM else GC_TASK_TRAY_START_INDEX
    source_start = _source_tray_start_index(transcription["sourceType"])
    slots = []
    for slot in transcription["slots"]:
        trays = []
        for tray in slot["trays"]:
            source_index = tray["trayIndex"]
            target_index = source_index - source_start + target_start
            entry = entries_by_position.get((slot["index"], source_index))
            trays.append({"trayIndex": target_index, "entry": replace(entry, tray_index=target_index) if entry else None})
        slots.append({**slot, "trays": trays})
    return {**transcription, "slots": slots}


def _build_chase_payload(entry: TranscriptionEntry, execution_mode: str) -> Dict[str, Any]:
    normalized_execution_mode = "MARKET" if _normalize_upper(execution_mode) == "MARKET" else "LIMIT_CHASE"
    target = _close_target_for_direction(entry.source_direction, entry.market_type)
    payload: Dict[str, Any] = {
        **_copy_trading_identity(entry.task),
        "strategy_name": "chase",
        "status": "WAITING_DISPATCH",
        "isPlaceholder": False,
        "marketType": entry.market_type,
        "market_type": entry.market_type,
        "side": target["side"],
        "amount": entry.filled_qty.text,
        "orderMode": "BY_BASE",
        "order_mode": "BY_BASE",
        "executionMode": normalized_execution_mode,
        "execution_mode": normalized_execution_mode,
        "chaseInterval": 1,
        "chase_interval": 1,
        "triggerPrice": 0,
        "trigger_price": 0,
        "_is_automated": True,
        "_si": entry.slot_index,
        "_ti": entry.tray_index,
        "_tk": TRAY_KIND_CPM_CLOSE,
    }
    if entry.market_type == "FUTURES":
        payload["futuresAction"] = "CLOSE"
        payload["action"] = "CLOSE"
        payload["futuresSide"] = target["side"]
        payload["closeSide"] = target["closeSide"]
        payload["close_side"] = target["closeSide"]
        payload["direction"] = "CLOSE_SHORT" if target["closeSide"] == "SHORT" else "CLOSE_LONG"
    else:
        payload["action"] = ""
        payload["futuresSide"] = "SELL"
        payload["spotSide"] = "SELL"
        payload["direction"] = "SELL"
    return payload


def _build_alert_slot() -> Dict[str, Any]:
    return {
        "index": 0,
        "role": "ALERT_GROUP",
        "status": "WAITING_CONFIG",
        "isLocked": False,
        "tasks": [],
    }


def _build_target_slots(transcription: Dict[str, Any], execution_mode: str, target_plan_type: str) -> List[Dict[str, Any]]:
    is_cpm = target_plan_type == SOURCE_TYPE_CPM
    slots = [_build_alert_slot()] if is_cpm else []
    for slot in transcription.get("slots") or []:
        tasks = []
        for tray in slot.get("trays") or []:
            entry = tray.get("entry")
            if isinstance(entry, TranscriptionEntry):
                payload = _build_chase_payload(entry, execution_mode)
                payload["_tk"] = TRAY_KIND_CPM_CLOSE if is_cpm else TRAY_KIND_GC
                tasks.append(payload)
        slots.append(
            {
                "index": int(slot.get("index") or 0),
                "role": "EXIT_TASK" if is_cpm else "GENERIC",
                "status": "WAITING_CONFIG",
                "isLocked": False,
                "title": slot.get("title") or "",
                "tasks": tasks,
            }
        )
    return slots


def _build_plan_params(
    *,
    source_plan: Dict[str, Any],
    transcription: Dict[str, Any],
    execution_mode: str,
    target_plan_type: str,
) -> Dict[str, Any]:
    quote_currency = _resolve_quote_currency(transcription, source_plan)
    entries: List[TranscriptionEntry] = transcription.get("entries") or []
    first_entry = entries[0] if entries else None
    first_target = (
        _close_target_for_direction(first_entry.source_direction, first_entry.market_type)
        if first_entry
        else {"cpmDirection": "OPEN_LONG"}
    )
    source_params = source_plan.get("params") if isinstance(source_plan.get("params"), dict) else {}
    params: Dict[str, Any] = {
        "type": "plan_both_CPM",
        "cpmMode": "CLOSE",
        "cpmTriggerType": "FORMULA",
        "cpmFormula": "",
        "defaultExecutionMode": "MARKET" if _normalize_upper(execution_mode) == "MARKET" else "CHASE",
        "direction": first_target["cpmDirection"],
        "totalAmount": 0,
        "symbol": f"MULTI/{quote_currency}",
        "quoteCurrency": quote_currency,
        "quote_currency": quote_currency,
    }
    if target_plan_type == SOURCE_TYPE_GC:
        params = {
            "type": "plan_both_gc",
            "symbol": f"MULTI/{quote_currency}",
            "quoteCurrency": quote_currency,
            "quote_currency": quote_currency,
        }
    for field in ("feedMode", "feed_mode", "marketFeedMode", "market_feed_mode"):
        value = source_params.get(field)
        if value not in (None, ""):
            params[field] = value
    return params


def _ensure_target_placeholders(
    tasks_db: Dict[str, Dict[str, Any]],
    plan_id: str,
    transcription: Dict[str, Any],
    target_plan_type: str,
) -> None:
    is_cpm = target_plan_type == SOURCE_TYPE_CPM
    if is_cpm:
        ensure_tray(tasks_db, plan_id, 0, ALERT_TRAY_START_INDEX, TRAY_KIND_CPM_ALERT)
        ensure_tray(tasks_db, plan_id, 0, ALERT_TRAY_START_INDEX + 1, TRAY_KIND_CPM_ALERT)
    for slot in transcription.get("slots") or []:
        slot_index = _to_int(slot.get("index"), None)
        if slot_index is None:
            continue
        for tray in slot.get("trays") or []:
            tray_index = _to_int(tray.get("trayIndex"), None)
            if tray_index is not None:
                ensure_tray(tasks_db, plan_id, slot_index, tray_index, TRAY_KIND_CPM_CLOSE if is_cpm else TRAY_KIND_GC)
    export_plan_trays_to_plan_state(tasks_db, plan_id)


def create_terminal_close_transcription_draft(
    *,
    tasks_db: Dict[str, Dict[str, Any]],
    source_plan_id: str,
    execution_mode: str,
    target_plan_type: str,
    merge_positions: bool,
) -> Dict[str, Any]:
    if target_plan_type not in {SOURCE_TYPE_CPM, SOURCE_TYPE_GC}:
        raise HTTPException(status_code=400, detail="INVALID_TRANSCRIPTION_TARGET_TYPE")
    source_plan = tasks_db.get(source_plan_id)
    if not isinstance(source_plan, dict):
        raise HTTPException(status_code=404, detail="PLAN_NOT_FOUND")

    normalized_execution_mode = "MARKET" if _normalize_upper(execution_mode) == "MARKET" else "CHASE"
    transcription = _build_transcription(tasks_db=tasks_db, source_plan_id=source_plan_id)
    if not transcription.get("canTranscribe"):
        raise HTTPException(status_code=400, detail="NO_TRANSCRIBABLE_CHILD")

    transcription = _prepare_target_transcription(transcription, target_plan_type, merge_positions)
    slots = _build_target_slots(transcription, normalized_execution_mode, target_plan_type)
    snapshot = module_plan_draft.create_draft_plan(
        plan_type="plan_both_CPM" if target_plan_type == SOURCE_TYPE_CPM else "plan_both_gc",
        params=_build_plan_params(
            source_plan=source_plan,
            transcription=transcription,
            execution_mode=normalized_execution_mode,
            target_plan_type=target_plan_type,
        ),
        slots=slots,
        client_create_key=f"terminal_close_{source_plan_id}_{uuid.uuid4().hex}",
    )
    target_plan_id = _normalize_text(snapshot.get("plan_id"))
    if not target_plan_id:
        raise HTTPException(status_code=500, detail="DRAFT_CREATE_FAILED")
    _ensure_target_placeholders(tasks_db, target_plan_id, transcription, target_plan_type)
    return module_plan_draft.build_plan_snapshot(target_plan_id)
