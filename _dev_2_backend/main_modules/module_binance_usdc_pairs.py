"""Binance USDC futures pair settings."""

from main_app.log_text import log_message
import json
from pathlib import Path
from typing import Any, Dict, List

from exchanges.futures.binance import BinanceAdapter
from exchanges.utils import dlog
from main_app.frontend_i18n import frontend_i18n as fi18n

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
BINANCE_USDC_PAIRS_PATH = DATA_DIR / "binance_usdc_pairs.json"


def _normalize_symbol(value: Any) -> str:
    return str(value or "").strip().upper().replace(" ", "")


def _normalize_list(values: Any) -> List[str]:
    source = values if isinstance(values, list) else []
    normalized: List[str] = []
    for item in source:
        text = _normalize_symbol(item)
        if not text or text in normalized:
            continue
        normalized.append(text)
    return normalized


def _ensure_data_dir():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _normalize_default_count(value: Any, fallback: int) -> int:
    try:
        normalized = int(value)
    except (TypeError, ValueError):
        return max(int(fallback), 0)
    return normalized if normalized >= 0 else max(int(fallback), 0)


def _build_response_payload(symbols: List[str], default_count: int) -> Dict[str, Any]:
    normalized_symbols = _normalize_list(symbols)
    normalized_default_count = _normalize_default_count(default_count, len(normalized_symbols))
    return {
        "symbols": normalized_symbols,
        "count": len(normalized_symbols),
        "default_count": normalized_default_count,
    }


def _save_pairs(symbols: List[str], default_count: int) -> Dict[str, Any]:
    _ensure_data_dir()
    payload = _build_response_payload(symbols, default_count)
    BINANCE_USDC_PAIRS_PATH.write_text(
        json.dumps(
            {
                "symbols": payload["symbols"],
                "default_count": payload["default_count"],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return payload


def load_state() -> Dict[str, Any]:
    try:
        if not BINANCE_USDC_PAIRS_PATH.exists():
            return _build_response_payload([], 0)
        parsed = json.loads(BINANCE_USDC_PAIRS_PATH.read_text(encoding="utf-8"))
        return _build_response_payload(parsed.get("symbols"), parsed.get("default_count"))
    except Exception:
        return _build_response_payload([], 0)


def load_pairs() -> List[str]:
    return load_state()["symbols"]


async def _fetch_futures_usdc_bases() -> List[str]:
    adapter = BinanceAdapter()
    try:
        await adapter.init_client()
        client = await adapter._ensure_markets()
        symbols = []
        for market in (getattr(client, "markets", {}) or {}).values():
            if not isinstance(market, dict):
                continue
            if str(market.get("quote") or "").strip().upper() != "USDC":
                continue
            base = _normalize_symbol(market.get("base"))
            if base:
                symbols.append(base)
        return _normalize_list(symbols)
    finally:
        try:
            await adapter.close_client()
        except Exception:
            pass


async def sync_pairs_from_binance(
    log_action: str = fi18n('ui.backend.text.module_binance_usdc_pairs_reset_pairs_from_binance_001'),
    log_prefix: str = "",
) -> Dict[str, Any]:
    futures_bases = await _fetch_futures_usdc_bases()
    payload = _save_pairs(futures_bases, len(futures_bases))
    prefix_text = f"{str(log_prefix or '').strip()} " if str(log_prefix or '').strip() else ""
    action_text = str(log_action or log_message('main_modules_module_binance_usdc_pairs.sync_list'))
    dlog("SETTINGS", f"{prefix_text}{action_text} | count={payload['default_count']}")
    return payload


async def reset_pairs_from_binance() -> Dict[str, Any]:
    return await sync_pairs_from_binance(
        log_action=fi18n('ui.backend.text.module_binance_usdc_pairs_reset_pairs_from_binance_001'),
        log_prefix="[BINANCE-USDC]",
    )


async def sync_pairs_from_binance_on_startup() -> Dict[str, Any]:
    return await sync_pairs_from_binance(
        log_action=fi18n('ui.backend.text.module_binance_usdc_pairs_sync_pairs_from_binance_on_startup_001'),
        log_prefix="",
    )


def build_response() -> Dict[str, Any]:
    return load_state()


def add_pair(symbol: str) -> Dict[str, Any]:
    normalized = _normalize_symbol(symbol)
    if not normalized:
        raise ValueError(fi18n("ui.backend.text.symbol_required"))

    current_state = load_state()
    current = current_state["symbols"]
    default_count = current_state["default_count"]
    if normalized in current:
        return {
            "symbols": current,
            "count": len(current),
            "default_count": default_count,
            "changed": False,
            "symbol": normalized,
        }

    updated = _save_pairs([*current, normalized], default_count)
    dlog("SETTINGS", log_message('main_modules_module_binance_usdc_pairs.add_pair_01', f"{normalized}", f"{updated['count']}"))
    return {
        "symbols": updated["symbols"],
        "count": updated["count"],
        "default_count": updated["default_count"],
        "changed": True,
        "symbol": normalized,
    }


def remove_pair(symbol: str) -> Dict[str, Any]:
    normalized = _normalize_symbol(symbol)
    if not normalized:
        raise ValueError(fi18n("ui.backend.text.symbol_required"))

    current_state = load_state()
    current = current_state["symbols"]
    default_count = current_state["default_count"]
    if normalized not in current:
        return {
            "symbols": current,
            "count": len(current),
            "default_count": default_count,
            "changed": False,
            "symbol": normalized,
        }

    updated = _save_pairs([item for item in current if item != normalized], default_count)
    dlog("SETTINGS", log_message('main_modules_module_binance_usdc_pairs.remove_pair_01', f"{normalized}", f"{updated['count']}"))
    return {
        "symbols": updated["symbols"],
        "count": updated["count"],
        "default_count": updated["default_count"],
        "changed": True,
        "symbol": normalized,
    }


def replace_pairs(symbols: Any) -> Dict[str, Any]:
    current_state = load_state()
    current_symbols = current_state["symbols"]
    default_count = current_state["default_count"]
    next_symbols = _normalize_list(symbols)

    if current_symbols == next_symbols:
        return {
            "symbols": current_symbols,
            "count": len(current_symbols),
            "default_count": default_count,
            "changed": False,
        }

    updated = _save_pairs(next_symbols, default_count)
    added = [symbol for symbol in updated["symbols"] if symbol not in current_symbols]
    removed = [symbol for symbol in current_symbols if symbol not in updated["symbols"]]
    dlog(
        "SETTINGS",
        log_message(
            'main_modules_module_binance_usdc_pairs.replace_pairs_01',
            f"{','.join(added) or log_message('main_modules_module_binance_usdc_pairs.replace_pairs_02')}",
            f"{','.join(removed) or log_message('main_modules_module_binance_usdc_pairs.replace_pairs_02')}",
            f"{updated['count']}",
        ),
    )
    return {
        "symbols": updated["symbols"],
        "count": updated["count"],
        "default_count": updated["default_count"],
        "changed": True,
    }
