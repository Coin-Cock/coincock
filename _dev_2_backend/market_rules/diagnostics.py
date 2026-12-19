"""市场规则的稳定短标识和归属日志。"""

from main_app.log_text import log_message
import json
from contextvars import ContextVar

from main_modules.module_market_data_id import market_data_ids


batch_logging_context = ContextVar("market_rule_batch_logging", default=False)
task_log_tag_context = ContextVar("market_rule_task_log_tag", default="")


def rule_id(key):
    return market_data_ids.allocate("rule", key)


def rule_details(rules):
    return json.dumps(rules, ensure_ascii=False, default=str)


def rule_label(entry):
    exchanges = {"binance": "Binance", "gateio": "Gate.io", "okx": "OKX",
                 "bybit": "Bybit", "bitget": "Bitget", "hyperliquid": "Hyperliquid",
                 "polymarket": "Polymarket"}
    exchange = entry["exchange"]
    market = "PERP" if entry["market_type"] == "FUTURES" else entry["market_type"]
    return f"{entry['symbol']} {exchanges.get(exchange, exchange)} {market}"


def log_rule(key, message):
    if batch_logging_context.get():
        return
    from exchanges.utils import dlog
    dlog(f"MKT_RULE-{rule_id(key)}", message)


def log_task_reference(owner, key, *, created, rules):
    if not owner.startswith("TASK:"):
        return
    from exchanges.utils import dlog
    tag = task_log_tag_context.get()
    if not tag:
        return
    marker = f"[MKT_RULE-{rule_id(key)}]"
    message = (log_message('market_rules_diagnostics.log_task_reference_02', f"{rule_details(rules)}", f"{marker}")
               if created else log_message('market_rules_diagnostics.log_task_reference_01', f"{marker}"))
    dlog(tag, message)
