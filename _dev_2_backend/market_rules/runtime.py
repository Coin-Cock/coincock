"""规则引用展示和手动批量操作。"""

from main_app.log_text import log_message
import time

from market_rules.store import log, store
from market_rules.diagnostics import batch_logging_context, rule_id


def release_finished_task_references():
    from main_app.state import ACTIVE_TASKS
    terminal = {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}
    owners = {owner for refs in list(store.references.values()) for owner in list(refs) if owner.startswith("TASK:")}
    for owner in owners:
        task = ACTIVE_TASKS.get(owner[5:])
        if task is None or task.get("status") in terminal:
            store.release(owner)


def summary():
    from main_app.state import ACTIVE_TASKS
    from main_modules.module_subscription_data import _format_task_strategy_label
    store.bootstrap()
    items = []
    terminal = {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED", "DRAFT", "WAITING_DISPATCH"}
    for key, entry in list(store.entries.items()):
        references = []
        for owner in store.active_owners(key):
            if owner.startswith("TASK:"):
                task_id = owner[5:]
                task = ACTIVE_TASKS.get(task_id)
                if not task or task.get("status") in terminal:
                    continue
                parent_id = str(task.get("parent_id") or "")
                references.append({"owner_key": owner, "task_id": task_id,
                                   "plan_id": parent_id or (task_id if task.get("strategy_name", "").startswith("plan_") else ""),
                                   "strategy_label": _format_task_strategy_label(task.get("strategy_name"), task),
                                   "status": task.get("status")})
            else:
                references.append({"owner_key": owner, "page": True})
        items.append({"feed_id": key, "rule_id": rule_id(key), "exchange": entry["exchange"], "market_type": entry["market_type"],
                      "symbol": entry["symbol"], "rules": entry["rules"], "updated_at": entry["updated_at"],
                      "last_used_at": entry["last_used_at"], "update_failed": entry.get("update_failed", False),
                      "ref_count": len(references), "references": references})
    return {"items": items, "revision": store.revision, "updated_at": time.time()}


async def refresh_all():
    store.bootstrap()
    keys = list(store.entries)
    since = time.time()
    failed = 0
    # 串行共用同一轮目录快照，避免同交易所同时刷新相同目录。
    token = batch_logging_context.set(True)
    try:
        for key in keys:
            try:
                await store.refresh(key, since=since)
            except Exception:
                failed += 1
    finally:
        batch_logging_context.reset(token)
    store.save()
    log(log_message('market_rules_runtime.refresh_all_02') if not failed else log_message(
        'market_rules_runtime.refresh_all_01',
        f"{failed}",
    ))
    return {"updated_count": len(keys) - failed, "failed_count": failed}
