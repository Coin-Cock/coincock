
from main_app.frontend_i18n import frontend_i18n as fi18n
from typing import Any, Dict, List


def _normalize_exchange(exchange: Any) -> str:
    return str(exchange or "").strip().lower()


def _grid02_log_tag(task_id: Any) -> str:
    return f"GRID02-{str(task_id or '')}"


def _require_polymarket(exchange: Any) -> None:
    if _normalize_exchange(exchange) != "polymarket":
        raise Exception(fi18n('ui.backend.text.grid02_batch_payloads_require_polymarket_001'))


def build_grid02_batch_place_request(
    exchange: str,
    client: Any,
    symbol: str,
    chunk: List[Dict[str, Any]],
    task_id: str,
) -> Dict[str, Any]:
    _require_polymarket(exchange)
    if not hasattr(client, "place_grid_limit_orders"):
        raise Exception(fi18n('ui.backend.text.grid02_batch_payloads_build_grid02_batch_place_request_001'))
    return {
        "client": client,
        "items": chunk,
        "log_tag": _grid02_log_tag(task_id),
    }


def build_grid02_batch_cancel_request(
    exchange: str,
    client: Any,
    symbol: str,
    chunk: List[Dict[str, Any]],
    task_id: str,
) -> Dict[str, Any]:
    _require_polymarket(exchange)
    if not hasattr(client, "cancel_orders"):
        raise Exception(fi18n('ui.backend.text.grid02_batch_payloads_build_grid02_batch_cancel_request_001'))
    return {
        "client": client,
        "order_ids": [str(item["order"]["order_id"]) for item in chunk],
        "log_tag": _grid02_log_tag(task_id),
    }


async def execute_grid02_batch_place(
    exchange: str,
    client: Any,
    request: Dict[str, Any],
) -> Any:
    _require_polymarket(exchange)
    return await request["client"].place_grid_limit_orders(
        request["items"],
        request["log_tag"],
    )


async def execute_grid02_batch_cancel(
    exchange: str,
    client: Any,
    request: Dict[str, Any],
) -> Any:
    _require_polymarket(exchange)
    return await request["client"].cancel_orders(
        request["order_ids"],
        request["log_tag"],
    )
