import asyncio
from collections import OrderedDict, defaultdict, deque
from datetime import datetime
from decimal import Decimal, localcontext
from uuid import uuid4

from kol_history.prices import fetch_latest_closes, last_closed_minute


def pair_calls(records, scope):
    waiting = defaultdict(deque)
    groups = []
    # calls() returns descending time and id. A same-second exit cannot close a new entry.
    for call in reversed(records):
        asset = ((call["prediction_provider"], call["token_id"]) if call["market"] == "PM"
                 else (call["base"], call["quote"]))
        queue = waiting[call["market"], asset, call["side"]]
        if call["action"] in ("BUY", "OPEN"):
            queue.append(call)
        elif queue and queue[0]["called_at"] < call["called_at"]:
            entries = []
            while queue and queue[0]["called_at"] < call["called_at"]:
                entries.append(queue.popleft())
            if scope["closed"]:
                groups.append((entries, call))
    if scope["unclosed"]:
        groups.extend((list(queue), None) for queue in waiting.values() if queue)
    return sorted(groups, key=lambda group: (group[0][0]["called_at"], group[0][0]["id"]))


def metrics(entries, end):
    if any(call["price"] is None for call in entries):
        return None, None
    with localcontext() as ctx:
        ctx.prec = 48
        prices = [Decimal(call["price"]) for call in entries]
        price = entries[0]["price"]
        if not all(prices):
            return (price if len(prices) == 1 else None), None
        if len(prices) > 1:
            # 每次投入一个单位的金额，持仓数量为各次入场价倒数之和。
            quantity = sum(Decimal(1) / value for value in prices)
            average = len(prices) / quantity
            # 在入场报价精度上多保留两位，避免循环小数挤占整张卡片。
            places = max(2, 2 - min(value.as_tuple().exponent for value in prices))
            price = format(average, f".{places}f").rstrip("0").rstrip(".")
        if end is None:
            return price, None
        # 等额时总收益率等于各笔收益率的平均值，不使用已舍入的展示均价。
        close = Decimal(end)
        roi = sum((close - value) / value for value in prices) / len(prices)
        return price, -roi if entries[0]["side"] == "SHORT" else roi


def summarize(known):
    wins = losses = 0
    with localcontext() as ctx:
        ctx.prec = 48
        gain = loss = Decimal(0)
        for row in known:
            value = row["roi"]
            if value > 0:
                gain += value
                wins += 1
            elif value < 0:
                loss -= value
                losses += 1
        return dict(
            priced=len(known), wins=wins, losses=losses,
            avg_win=str(gain / wins) if wins else None,
            avg_loss=str(-loss / losses) if losses else None,
            payoff=str(gain * losses / (loss * wins)) if wins and losses else None,
            factor=str(gain / loss) if losses else None,
            expectancy=str((gain - loss) / len(known)) if known else None,
        )


class Performance:
    def __init__(self, rows, minute):
        self.minute = minute
        self.rows = {row["id"]: row for row in rows}
        known = [row for row in rows if row["roi"] is not None]
        self.summary = dict(total=len(rows), **summarize(known))
        self.by_return = sorted(known, key=lambda r: r["roi"])
        self.unknown = [row for row in rows if row["roi"] is None]
        self.by_time = rows
        for row in known:
            row["roi"] = str(row["roi"])

    def page(self, page, size, sort, descending):
        size = size or max(1, len(self.rows))
        pages = max(1, (len(self.rows) + size - 1) // size)
        page = min(page, pages)
        start = (page - 1) * size
        stop = start + size
        ordered = self.by_time if sort == "time" else self.by_return
        if descending:
            records = ordered[max(0, len(ordered) - stop):max(0, len(ordered) - start)][::-1]
        else:
            records = ordered[start:stop]
        if sort == "roi" and stop > len(ordered):
            records += self.unknown[max(0, start - len(ordered)):stop - len(ordered)]
        return dict(records=records, page=page, pages=pages)


async def calculate(store, kol_id, scope, identity):
    def read_pairs():
        return pair_calls(store.calls(kol_id, 1, 0)["records"], scope)

    pairs = await asyncio.to_thread(read_pairs) if any(scope.values()) else []
    minute = last_closed_minute()
    cutoff = minute + 60_000
    waiting = {entries[0]["id"] for entries, exit_call in pairs
               if datetime.fromisoformat((exit_call or entries[-1])["called_at"]).timestamp() * 1000 >= cutoff}
    prices = await fetch_latest_closes([
        (entries[0]["id"], entries[0], entries[0]["price_provider"])
        for entries, _ in pairs if entries[0]["id"] not in waiting
    ], identity, minute) if len(waiting) < len(pairs) else {}
    rows = []
    for entries, exit_call in pairs:
        call = entries[0]
        awaiting_close = call["id"] in waiting
        latest = None if awaiting_close else prices[call["id"]]
        price, roi = metrics(entries, exit_call["price"] if exit_call else latest)
        rows.append({
            **{key: call[key] for key in ("id", "market", "base", "quote", "side", "market_question",
                                           "prediction_provider", "token_id", "price_provider", "called_at")},
            "entries": [{"time": entry["called_at"], "price": entry["price"], "source": entry["source"]}
                        for entry in entries],
            "exit_source": exit_call["source"] if exit_call else None,
            "price": price,
            "exit_at": exit_call["called_at"] if exit_call else None,
            "exit_price": exit_call["price"] if exit_call else None,
            "latest": latest,
            "awaiting_close": awaiting_close,
            "roi": roi,
        })
    return Performance(rows, minute)


# Each refresh has its own immutable page window, including across concurrent clients.
_snapshots = OrderedDict()


def publish(kol_id, result):
    token = uuid4().hex
    _snapshots[kol_id, token] = result
    while len(_snapshots) > 12:
        _snapshots.popitem(last=False)
    return token


def discard(kol_id):
    for key in list(_snapshots):
        if key[0] == kol_id:
            del _snapshots[key]


def snapshot(kol_id, token):
    key = kol_id, token
    if key in _snapshots:
        _snapshots.move_to_end(key)
        return _snapshots[key]
    return None
