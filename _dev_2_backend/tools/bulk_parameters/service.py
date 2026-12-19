"""后台任务独立于页面生命周期；同一时间只允许一个批量调参任务。"""

from main_app.log_text import log_message
import asyncio
import re
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from exchanges.utils import dlog
from main_modules import module_position, module_order_runtime
from main_modules.runtime_scene import SCENE_TOOLS_BULK_PARAMETERS
from tools.bulk_parameters import venues
from tools.bulk_parameters.leverage import apply_leverage, supported_request
from tools.bulk_parameters.leverage_scopes import ScopeUnavailable

CURRENT_JOB = None
RUNNER = None
SCENE = SCENE_TOOLS_BULK_PARAMETERS

def now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def validate_request(payload):
    if payload.exchange not in venues.QUOTES:
        return "unsupported_exchange"
    if not payload.leverage_settings and not payload.adjust_margin:
        return "choose_action"
    if not payload.quotes or not set(payload.quotes).issubset(venues.QUOTES[payload.exchange]):
        return "choose_quotes"
    if payload.adjust_margin and payload.margin_mode not in ("cross", "isolated"):
        return "choose_margin"
    if payload.adjust_margin and payload.exchange == "okx":
        return "okx_order_margin"
    if payload.exchange in ("okx", "gateio"):
        scopes = {"cross", "isolated_long", "isolated_short"}
    elif payload.exchange in ("bybit", "bitget") and payload.adjust_margin and payload.margin_mode == "isolated":
        scopes = {"isolated_long", "isolated_short"}
    else:
        scopes = {"unified"}
    if not set(payload.leverage_settings).issubset(scopes):
        return "invalid_leverage_scope"
    for leverage in payload.leverage_settings.values():
        if leverage <= 0:
            return "invalid_leverage"
        value = Decimal(str(leverage))
        if payload.exchange in ("bybit", "okx", "gateio"):
            valid = value >= 1 and value.normalize().as_tuple().exponent >= -2
        else:
            valid = value == value.to_integral_value()
        if not valid:
            return "invalid_leverage"
    if any(not re.fullmatch(r"[A-Z0-9][A-Z0-9._-]*", base) for base in payload.excluded):
        return "invalid_symbols"
    return ""


def job_snapshot():
    return dict(CURRENT_JOB) if CURRENT_JOB else {"status": "IDLE"}


def start_job(payload):
    global CURRENT_JOB, RUNNER
    if CURRENT_JOB and CURRENT_JOB["status"] == "RUNNING":
        return None
    CURRENT_JOB = {
        "id": uuid4().hex, "status": "RUNNING", "exchange": payload.exchange,
        "account": payload.account, "started_at": now(), "finished_at": None,
        "total": 0, "excluded": 0, "success": 0, "failed": 0, "skipped": 0,
        "leverage_success": 0, "leverage_failed": 0,
        "leverage_capped": 0, "leverage_cap_examples": [],
        "leverage_details": {
            scope: {"success": 0, "failed": 0, "skipped": 0, "capped": 0}
            for scope in payload.leverage_settings
        },
        "margin_success": 0, "margin_failed": 0, "code": "", "errors": [],
    }
    RUNNER = asyncio.create_task(run_job(payload, CURRENT_JOB))
    return job_snapshot()


async def refresh_snapshots(adapter, exchange, account):
    adapter.set_position_log_context(scene=SCENE)
    positions = await adapter.fetch_all_positions_cache()
    module_position.publish_external_position_snapshot(
        exchange, account, "FUTURES", positions, scene=SCENE,
    )
    orders = await adapter.client.fetch_open_orders()
    module_order_runtime.publish_external_order_snapshot(
        exchange, account, "FUTURES", orders, adapter, scene=SCENE,
    )
    position_bucket = module_position.build_bucket_runtime_snapshot(exchange, account, "FUTURES")
    order_bucket = module_order_runtime.build_bucket_runtime_snapshot(exchange, account, "FUTURES")
    busy = {
        (row["symbol"], row["quote_currency"])
        for row in position_bucket["positions"]
        if float(row["long"]) != 0 or float(row["short"]) != 0
    }
    for row in order_bucket["orders"]:
        if not row["base"] or not row["quote"]:
            raise ValueError("unresolved_open_order")
        busy.add((row["base"], row["quote"]))
    return busy


async def run_job(payload, job):
    error_counts = Counter()
    dlog("TOOLS", log_message(
        'tools_bulk_parameters_service.run_job_10',
        f"{payload.exchange}",
        f"{payload.account}",
        f"{log_message('tools_bulk_parameters_service.run_job_13') if payload.leverage_settings else log_message('tools_bulk_parameters_service.run_job_12')}",
        f"{log_message('tools_bulk_parameters_service.run_job_13') if payload.adjust_margin else log_message('tools_bulk_parameters_service.run_job_12')}",
        f"{', '.join(payload.quotes)}",
        f"{len(payload.excluded)}",
    ))
    if payload.leverage_settings:
        dlog("TOOLS", log_message('tools_bulk_parameters_service.run_job_09') + "\n".join(
            log_message("tools_bulk_parameters_service.leverage_request_line",
                        log_message(f"tools_bulk_parameters_service.scope_{scope}"), f"{value:g}")
            for scope, value in payload.leverage_settings.items()
        ))
    try:
        async with venues.open_adapter(payload.exchange, payload.account) as adapter:
            client = adapter.client
            if payload.adjust_margin:
                reason = await venues.margin_capability(client, payload.exchange)
                if reason:
                    job["code"] = reason
                    return
            busy = await refresh_snapshots(adapter, payload.exchange, payload.account)
            all_markets = venues.eligible_markets(client, payload.exchange)
            markets = [
                market for market in all_markets
                if market["quote"] in payload.quotes
            ]
            targets = [
                market for market in markets
                if market["base"] not in payload.excluded
                and (market["base"], market["quote"]) not in busy
            ]
            job["total"], job["excluded"] = len(targets), len(markets) - len(targets)
            rules = await venues.leverage_rules(client, payload.exchange, all_markets) if payload.leverage_settings else {}
            dlog("TOOLS", log_message(
                'tools_bulk_parameters_service.run_job_08',
                f"{payload.exchange}",
                f"{payload.account}",
                f"{len(targets)}",
                f"{job['excluded']}",
            ))
            for index, market in enumerate(targets):
                symbol = market["symbol"]
                margin_skip = venues.margin_skip_reason(
                    payload.exchange, market, payload.margin_mode,
                ) if payload.adjust_margin else ""
                if margin_skip:
                    job["skipped"] += 1
                    error_counts[margin_skip] += 1
                    for stats in job["leverage_details"].values():
                        stats["skipped"] += 1
                    continue
                failed, applied = False, False
                # 先设置保证金模式，再设置杠杆；模式失败时不继续修改该品种。
                actions = []
                if payload.adjust_margin:
                    actions.append(("margin", payload.margin_mode))
                actions.extend(payload.leverage_settings.items())
                for action, value in actions:
                    stats = job["leverage_details"].get(action)
                    if action != "margin" and not supported_request(value, rules[market["id"]]):
                        stats["skipped"] += 1
                        error_counts["leverage_limit"] += 1
                        continue
                    try:
                        if action != "margin":
                            outcome = await apply_leverage(
                                client, payload.exchange, market, value, rules[market["id"]], action,
                            )
                            stats["success"] += 1
                            job["leverage_success"] += 1
                            if outcome["capped"]:
                                stats["capped"] += 1
                                job["leverage_capped"] += 1
                                if len(job["leverage_cap_examples"]) < 3:
                                    example = {"symbol": symbol, "scope": action, "requested": value, "effective": outcome["effective"]}
                                    job["leverage_cap_examples"].append(example)
                                    dlog("TOOLS", log_message(
                                        'tools_bulk_parameters_service.run_job_07',
                                        f"{symbol}",
                                        log_message(f"tools_bulk_parameters_service.scope_{action}"),
                                        f"{value:g}",
                                        f"{outcome['effective']:g}",
                                    ))
                        else:
                            await venues.set_margin(client, payload.exchange, market, value)
                            job["margin_success"] += 1
                        applied = True
                    except ScopeUnavailable as exc:
                        stats["skipped"] += 1
                        error_counts[str(exc)] += 1
                    except Exception as exc:
                        job["margin_failed" if action == "margin" else "leverage_failed"] += 1
                        if stats is not None:
                            stats["failed"] += 1
                        failed = True
                        error_counts["margin_rejected" if action == "margin" else "leverage_rejected"] += 1
                        if len(job["errors"]) < 3:
                            job["errors"].append({"symbol": symbol, "action": action})
                            action_text = log_message(f"tools_bulk_parameters_service.scope_{action}")
                            detail = getattr(exc, "body", None) or str(exc)
                            dlog("TOOLS", log_message(
                                'tools_bulk_parameters_service.run_job_06',
                                f"{symbol}",
                                f"{action_text}",
                                f"{detail[:300]}",
                            ))
                        if action == "margin":
                            for item in job["leverage_details"].values():
                                item["skipped"] += 1
                            break
                job["failed" if failed else "success" if applied else "skipped"] += 1
                if (index + 1) % 100 == 0:
                    dlog("TOOLS", log_message(
                        'tools_bulk_parameters_service.run_job_05',
                        f"{payload.exchange}",
                        f"{payload.account}",
                        f"{index + 1}",
                        f"{len(targets)}",
                        f"{job['success']}",
                        f"{job['failed']}",
                        f"{job['skipped']}",
                    ))
                await asyncio.sleep(0.25)
    except asyncio.CancelledError:
        job["code"] = "interrupted"
        raise
    except Exception as exc:
        job["code"] = "execution_failed"
        dlog("TOOLS", log_message(
            'tools_bulk_parameters_service.run_job_04',
            f"{payload.exchange}",
            f"{payload.account}",
            f"{type(exc).__name__}",
            f"{str(exc)[:400]}",
        ))
    finally:
        job["status"] = "FAILED" if job["code"] else "COMPLETED"
        job["finished_at"] = now()
        job["reasons"] = dict(error_counts)
        dlog("TOOLS", log_message(
            'tools_bulk_parameters_service.run_job_03',
            f"{payload.exchange}",
            f"{payload.account}",
            f"{job['total']}",
            f"{job['excluded']}",
            f"{job['success']}",
            f"{job['failed']}",
            f"{job['skipped']}",
            f"{job['leverage_success']}",
            f"{job['leverage_failed']}",
            f"{job['leverage_capped']}",
            f"{job['margin_success']}",
            f"{job['margin_failed']}",
            f"{job['status']}",
            f"{job['code'] or log_message('tools_bulk_parameters_service.run_job_11')}",
        ))
        if error_counts:
            details = "\n".join(
                log_message("tools_bulk_parameters_service.error_count_line",
                            log_message(f"tools_bulk_parameters_service.error_{key}"), count)
                for key, count in error_counts.items()
            )
            dlog("TOOLS", log_message('tools_bulk_parameters_service.run_job_02', f"{details}"))
        if job["leverage_details"]:
            details = "\n".join(
                log_message(
                    "tools_bulk_parameters_service.leverage_result_line",
                    log_message(f"tools_bulk_parameters_service.scope_{scope}"),
                    stats["success"], stats["failed"], stats["skipped"], stats["capped"],
                )
                for scope, stats in job["leverage_details"].items()
            )
            dlog("TOOLS", log_message('tools_bulk_parameters_service.run_job_01', f"{details}"))
