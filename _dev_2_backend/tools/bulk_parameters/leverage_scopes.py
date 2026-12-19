"""批量调参的全仓及逐仓多空设置；只修改明确选择的杠杆范围。"""

from decimal import Decimal
import json


class ScopeUnavailable(ValueError):
    """当前持仓模式不支持所选方向；不得改写为统一杠杆。"""


async def set_scoped_leverage(client, exchange, market, leverage, scope):
    value = format(Decimal(str(leverage)).normalize(), "f")
    native = market["id"]
    if exchange == "okx":
        params = {"instId": native, "lever": value}
        if scope == "cross":
            params["mgnMode"] = "cross"
        else:
            response = await client._call(client._ensure_account().get_account_config)
            client._unwrap_okx_result(response, "account-config")
            if response["data"][0]["posMode"] != "long_short_mode":
                raise ScopeUnavailable("direction_requires_hedge")
            params.update(mgnMode="isolated", posSide=scope.removeprefix("isolated_"))
        response = await client._call(client._ensure_account().set_leverage, **params)
        return client._unwrap_okx_result(response, "set-leverage")
    if exchange == "gateio":
        if scope != "cross":
            def account_mode():
                response = client._ensure_futures_api().list_futures_accounts(
                    client._settle(), _preload_content=False,
                )
                try:
                    return json.loads(response.read().decode("utf-8"))["position_mode"]
                finally:
                    response.close()
                    response.release_conn()
            if await client._call(account_mode) != "dual_plus":
                raise ScopeUnavailable("gate_split_required")
        params = {} if scope == "cross" else {"dual_side": f"dual_{scope.removeprefix('isolated_')}"}
        return await client._call(
            client._ensure_futures_api().update_contract_position_leverage,
            client._settle(), native, value, "cross" if scope == "cross" else "isolated",
            **params,
        )
    if exchange == "bybit":
        if scope == "unified":
            return await client.set_leverage(market["symbol"], leverage)
        session = client._ensure_session(with_auth=True)
        response = await client._call(session.get_positions, category="linear", symbol=native)
        if response.get("retCode") != 0:
            raise ValueError(f"bybit_positions_rejected:{response}")
        rows = {row["positionIdx"]: row for row in response["result"]["list"]}
        if not {1, 2}.issubset(rows) or any(row.get("tradeMode") != 1 for row in rows.values()):
            raise ScopeUnavailable("direction_requires_hedge")
        # Bybit 必须同时传入两侧倍数；未勾选的一侧严格保留当前值。
        params = {"buyLeverage": rows[1]["leverage"], "sellLeverage": rows[2]["leverage"]}
        if not all(params.values()):
            raise ValueError("current_leverage_unavailable")
        params["buyLeverage" if scope == "isolated_long" else "sellLeverage"] = value
        response = await client._call(session.set_leverage, category="linear", symbol=native, **params)
        if response.get("retCode") not in (0, 110043):
            raise ValueError(f"bybit_leverage_rejected:{response}")
        return response
    if exchange == "bitget":
        api = client._ensure_account_api()
        params = {
            "symbol": native, "productType": f'{market["quote"]}-FUTURES',
            "marginCoin": market["quote"],
        }
        response = await client._call(api.account, params)
        if response.get("code") != "00000":
            raise ValueError(f"bitget_account_rejected:{response}")
        account = response["data"]
        hedged_isolated = account["marginMode"] == "isolated" and account["posMode"] == "hedge_mode"
        if scope == "unified":
            if hedged_isolated:
                params.update(longLeverage=value, shortLeverage=value)
            else:
                params["leverage"] = value
        else:
            if not hedged_isolated:
                raise ScopeUnavailable("direction_requires_hedge")
            side = scope.removeprefix("isolated_")
            params.update(
                longLeverage=str(account["isolatedLongLever"]),
                shortLeverage=str(account["isolatedShortLever"]),
            )
            params[f"{side}Leverage"] = value
        try:
            return await client._call(api.setLeverage, params)
        except Exception as exc:
            if client._is_nonfatal_leverage_message(exc):
                return {"noop": True}
            raise
    raise ValueError("unsupported_leverage_scope")
