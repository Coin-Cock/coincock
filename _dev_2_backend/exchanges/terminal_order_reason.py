"""Translate venue-specific terminal evidence for display without changing execution policy."""

import re

from exchanges.core.auth_failure import is_auth_failure
from main_app.frontend_i18n import frontend_i18n as fi18n, frontend_i18n_key


def _key(reason):
    return fi18n(f"ui.backend.text.{reason}")


def _group(**groups):
    return {value: reason for reason, values in groups.items() for value in values.split()}


HYPERLIQUID_CANCEL = _group(
    terminal_external_user_cancel="canceled cancelled",
    terminal_margin_cancel="margincanceled",
    terminal_vault_withdrawal="vaultwithdrawalcanceled",
    terminal_open_interest_cap="openinterestcapcanceled",
    terminal_self_trade="selftradecanceled",
    terminal_reduce_only_cancel="reduceonlycanceled",
    terminal_linked_order_cancel="siblingfilledcanceled",
    terminal_delisted="delistedcanceled",
    terminal_liquidated="liquidatedcanceled",
    terminal_scheduled_cancel="scheduledcancel",
    ioc_not_filled_auto_cancelled="ioccancelrejected",
)
HYPERLIQUID_REJECT = _group(
    terminal_price_increment="tickrejected",
    order_amount_below_exchange_min="mintradentlrejected",
    order_failed_insufficient_margin="perpmarginrejected",
    terminal_reduce_only_reject="reduceonlyrejected",
    post_only_rejected_maker="badalopxrejected",
    trigger_price_invalid="badtriggerpxrejected",
    terminal_no_liquidity="marketordernoliquidityrejected",
    terminal_open_interest_cap=(
        "positionincreaseatopeninterestcaprejected positionflipatopeninterestcaprejected "
        "tooaggressiveatopeninterestcaprejected openinterestincreaserejected"
    ),
    order_failed_insufficient_balance="insufficientspotbalancerejected",
    terminal_oracle_price="oraclerejected",
    terminal_position_limit="perpmaxpositionrejected",
)

_ORDER_REASONS = {
    "binance": _group(
        terminal_self_trade="expiry:1 expired_in_match trade_prevention",
        terminal_ioc_self_trade="expiry:3",
        terminal_ioc_remainder="expiry:2",
        terminal_reduce_only_conflict="expiry:4",
        terminal_liquidated="expiry:5",
        terminal_gte_cancel="expiry:6",
        terminal_delisted="expiry:7",
        terminal_trigger_parent_ended="expiry:8",
        terminal_market_remainder="expiry:9",
        terminal_no_liquidity="insufficient_liquidity",
        terminal_exchange_system_cancel="exchange_canceled",
        terminal_linked_order_cancel="oco_trigger",
        terminal_price_limit="execution_rule_price_range_exceeded",
        terminal_notional_range="insufficient_quote_notional_limit",
        terminal_order_replaced="exhausted",
        terminal_order_expired="expired",
    ),
    "okx": _group(
        terminal_exchange_system_cancel="cancel:0",
        terminal_external_user_cancel="cancel:1",
        terminal_mmp_user_cancel="cancel:38",
        terminal_margin_cancel="cancel:2 cancel:34",
        terminal_other_order_margin="cancel:35",
        terminal_liquidation_risk="cancel:3",
        terminal_borrowing_limit="cancel:4",
        terminal_adl="cancel:6",
        terminal_delivery="cancel:7",
        terminal_funding_balance="cancel:9",
        terminal_contract_expired="cancel:10",
        fok_not_fully_filled_cancelled="cancel:13",
        terminal_ioc_remainder="cancel:14",
        terminal_price_limit="cancel:15",
        terminal_slippage_limit="cancel:27",
        terminal_index_price_limit="cancel:43",
        terminal_rpi_price="cancel:45",
        terminal_position_closed="cancel:17 cancel:21",
        terminal_scheduled_cancel="cancel:20",
        terminal_reduce_only_priority="cancel:22 cancel:23",
        terminal_delta_cancel="cancel:46",
        post_only_rejected_maker="cancel:31 31:post_only_will_take_liquidity",
        terminal_self_trade="cancel:32",
        terminal_match_limit="cancel:33",
        terminal_linked_stop_loss_cancel="cancel:36 cancel:37",
        terminal_market_maker_protection="cancel:39 mmp_canceled",
        terminal_chase_distance="cancel:42",
        terminal_conversion_balance="cancel:44",
    ),
    "bybit": _group(
        terminal_external_user_cancel="cancelbyuser ec_percancelrequest",
        terminal_reduce_only_cancel="cancelbyreduceonly",
        terminal_liquidation_risk="cancelbyprepareliq cancelallbeforeliq",
        terminal_adl="cancelbyprepareadl cancelallbeforeadl",
        terminal_exchange_system_cancel="cancelbyadmin",
        terminal_delisted="cancelbysettle",
        terminal_delivery="cancelbydelivery",
        terminal_position_closed="cancelbytpsltsclear",
        terminal_self_trade="cancelbysmp cancelbycrossselfmuch ec_byselfmatch ec_stopbyselfmatch",
        terminal_disconnect_cancel="cancelbydcp",
        terminal_linked_order_cancel="cancelbyocotpcanceledbysltriggered cancelbyocoslcanceledbytptriggered",
        terminal_order_cost="cancelbycannotaffordordercost",
        terminal_exchange_risk="cancelbypmtrialmmoverequity cancelbyaccountblocking ec_securitystatusfail",
        terminal_market_maker_protection="cancelbymmptriggered ec_cancelbymmp",
        terminal_match_limit="cancelbycrossreachmaxtradenum ec_reachmaxtradenum",
        terminal_price_limit="ec_reachriskpricelimit ec_reachmarketpricelimit ec_limitorderinvalidprice",
        terminal_price_increment="ec_invalidpricescale",
        terminal_no_liquidity="ec_noenoughqtytofill ec_noimmediateqtytofill",
        post_only_rejected_maker="ec_postonlywilltakeliquidity",
        terminal_order_replaced="ec_cancelreplaceorder",
        terminal_market_unavailable="ec_invalidsymbolstatus ec_incallauctionstatus",
        terminal_tif_unfilled="ec_cancelfornofullfill",
        terminal_remaining_value_zero="ec_cancelbyordervaluezero ec_cancelbymatchvaluezero",
        terminal_duplicate_order="ec_duplicatedclordid",
        order_qty_invalid="ec_ecinvalidqty ec_qtycannotbezero ec_invalidamount",
        terminal_order_id_invalid="ec_missingclordid ec_missingorigclordid ec_clordidorigclordidarethesame",
        terminal_order_not_found="ec_origclordiddoesnotexist ec_ordernotexist",
        terminal_cancel_too_late="ec_toolatetocancel",
        terminal_time_in_force_invalid="ec_unknowntimeinforce ec_marketordernosupporttif ec_marketordercannotbepostonly",
        terminal_order_payload_invalid="ec_unknownordertype ec_unknownside ec_marketorderpriceisnotzero ec_invalidsmptype",
    ),
    "bitget": _group(
        terminal_match_limit="trade_max_deal_size_cancel",
        terminal_trade_restriction="trade_too_many_times_cancel",
        terminal_qty_min_cancel="trade_count_too_small",
        fok_not_fully_filled_cancelled="fok_not_full_cancel",
        terminal_ioc_remainder="ioc_not_full_cancel",
        post_only_rejected_maker="post_only_fill_cancel bitget_post_only_fill_cancel",
        terminal_self_trade="self_trade_cancel stp_cancel",
        terminal_linked_order_cancel="tpsl_plan_cancel",
        terminal_position_changed="back_contract_cancel",
        terminal_exchange_risk="delegated_risk_order_cancel",
        terminal_copy_trade_cancel="trader_order_cancel",
        terminal_delivery="delivery_order_cancel",
        terminal_order_replaced="modify_limit_order",
        terminal_slippage_limit="slippage_cancel",
        terminal_adl="adl_cancel",
        terminal_liquidation_risk="penetrate_cancel",
        terminal_liquidation_or_reduction="burst_cancel",
        terminal_auction_cancel="call_auction_cancel",
        terminal_price_limit="limit_price_exceed_cancel",
        terminal_request_expired="cancel_receivewindow",
        exchange_order_external_cancelled="normal_cancel",
    ),
    "gateio": _group(
        terminal_external_user_cancel="finish:canceled finish:cancelled",
        terminal_liquidated="liquidated liquidate_cancelled",
        terminal_ioc_remainder="ioc",
        terminal_adl="auto_deleveraged auto_deleveraging",
        terminal_reduce_only_cancel="reduce_only",
        terminal_reduce_only_settlement="reduce_out",
        terminal_position_closed="position_closed position_close",
        terminal_self_trade="stp",
        terminal_qty_min_cancel="small",
        terminal_no_liquidity="depth_not_enough trader_not_enough",
        terminal_price_limit="price_protect_cancelled",
        terminal_market_unavailable="unified_check_failed",
        post_only_rejected_maker="poc",
        fok_not_fully_filled_cancelled="fok",
        terminal_order_expired="expired",
    ),
    "hyperliquid": HYPERLIQUID_CANCEL | HYPERLIQUID_REJECT,
    "polymarket": _group(
        terminal_market_resolved="canceled_market_resolved",
        terminal_order_expired="expired",
    ),
}

_SUBMISSION_CODES = {
    "binance": _group(
        terminal_execution_unknown="-1006",
        terminal_request_timeout="-1007",
        terminal_exchange_unavailable="-1016",
        terminal_time_in_force_invalid="-1115",
        terminal_order_not_found="-2013",
        order_failed_insufficient_margin="-2019",
        order_failed_insufficient_balance="-2018",
        terminal_insufficient_position="-2024",
        terminal_position_limit="-2027",
        terminal_reduce_only_reject="-2022 -4118",
        cond_trigger_price_immediate_invalid="-2021",
        grid01_error_text_normalize_binance_detail_001="-2025",
        terminal_price_limit="-4016 -4024 -4131",
        terminal_price_increment="-4014",
        order_qty_below_exchange_min="-4004",
        order_amount_below_exchange_min="-4164",
        fok_rejected_cancelled="-5021",
        post_only_rejected_maker="-5022",
        terminal_rate_limit="-1003 -1008 -1015",
    ),
    "okx": _group(
        order_failed_insufficient_funds="51008",
        order_failed_insufficient_balance="51008_1000 51008_1002 51008_1009 51008_1015 51008_1020",
        order_failed_insufficient_margin="51008_1001 51008_1003",
        terminal_borrowing_limit="51008_1004 51008_1005 51008_1006 51008_1007 51008_1017 51008_1018 51008_1019",
        terminal_exchange_risk="51008_1010",
        terminal_price_limit="51006",
        order_qty_below_exchange_min="51007 51020",
        terminal_order_size_limit="51005",
        terminal_market_unavailable="51021 51022",
        terminal_reduce_only_reject="51134 51148 51170 51171",
        terminal_request_timeout="51149",
        terminal_open_order_limit="51174",
        terminal_no_liquidity="51140 51142",
        terminal_rate_limit="50011 50061",
    ),
    "bybit": _group(
        order_failed_insufficient_balance="110004 110007 110012 170131",
        order_failed_insufficient_margin="110006",
        terminal_reduce_only_reject="110017",
        terminal_price_limit="110003 30208 30209 170132 170133 170192 170193 170194",
        terminal_position_limit="110021",
        terminal_open_order_limit="110009 110020",
        terminal_qty_increment="170137 170148",
        terminal_price_increment="170134",
        order_qty_below_exchange_min="170136",
        order_amount_below_exchange_min="170140",
        terminal_duplicate_order="170141",
        terminal_market_unavailable="170151 170157",
        terminal_request_timeout="10000 170007 170146 170147",
        terminal_rate_limit="10006 170005",
    ),
    "bitget": _group(
        terminal_order_size_limit="40762",
        order_failed_insufficient_balance="43012",
        terminal_open_order_limit="43005",
        order_qty_below_exchange_min="43006",
        order_amount_below_exchange_min="43010",
        terminal_price_limit="43008 43009",
    ),
    "gateio": _group(
        order_failed_insufficient_balance="balance_not_enough",
        order_failed_insufficient_margin="margin_not_enough",
        terminal_reduce_only_reject="reduce_only_order",
        post_only_rejected_maker="order_poc_immediate",
        terminal_price_limit="price_too_high price_too_low order_price_deviate_excessively",
        order_amount_below_exchange_min="amount_too_little",
        order_qty_below_exchange_min="order_size_too_small",
        terminal_rate_limit="too_many_requests",
    ),
}

_CODE_FIELD = re.compile(r"""(?:\b(?:retcode|errcode|scode|code|label)['"]?\s*[:=]\s*['"]?|\[)(-?\w+)""", re.I)

_EXCHANGE_PHRASES = {
    "binance": {
        "filter failure: price_filter": "terminal_price_increment",
        "filter failure: lot_size": "terminal_qty_increment",
        "filter failure: min_notional": "order_amount_below_exchange_min",
        "filter failure: notional": "terminal_notional_range",
        "order would immediately match and take": "post_only_rejected_maker",
        "order would trigger immediately": "cond_trigger_price_immediate_invalid",
        "reduce only reject": "terminal_reduce_only_reject",
        "reduceonly order is rejected": "terminal_reduce_only_reject",
    },
    "okx": {
        "the post-only order will take liquidity": "post_only_rejected_maker",
        "post-only order would take liquidity": "post_only_rejected_maker",
        "self trade prevention": "terminal_self_trade",
        "self-trade prevention": "terminal_self_trade",
        "cancel all after": "terminal_scheduled_cancel",
        "liquidation risk": "terminal_liquidation_risk",
        "maximum number of maker orders matched": "terminal_match_limit",
    },
    "hyperliquid": {
        "price must be divisible by tick size": "terminal_price_increment",
        "order must have minimum value": "order_amount_below_exchange_min",
        "order could not immediately match against any resting orders": "terminal_no_liquidity",
        "post only order will be rejected": "post_only_rejected_maker",
        "cannot place reduce only order": "terminal_reduce_only_reject",
        "price too far from oracle": "terminal_oracle_price",
    },
    "polymarket": {
        "invalid order payload": "terminal_order_payload_invalid",
        "invalid orderid": "terminal_order_id_invalid",
        "owner of the api key": "exchange_auth_failed",
        "signer address has to be the address of the api key": "exchange_auth_failed",
        "address banned": "terminal_account_restricted",
        "address in closed only mode": "terminal_pm_close_only_mode",
        "trading is currently cancel-only": "terminal_pm_cancel_only_mode",
        "too many orders in payload": "terminal_batch_size_limit",
        "invalid_order_min_tick_size": "terminal_price_increment",
        "invalid_order_min_size": "order_qty_below_exchange_min",
        "invalid_order_duplicated": "terminal_duplicate_order",
        "invalid_order_not_enough_balance": "pm_insufficient_position_or_allowance",
        "invalid_order_expiration": "terminal_invalid_expiration",
        "fok_order_not_filled": "fok_rejected_cancelled",
        "market_not_ready": "terminal_market_unavailable",
        "not enough balance / allowance": "pm_insufficient_position_or_allowance",
        "not enough balance or allowance": "pm_insufficient_position_or_allowance",
        "minimum tick size rule": "terminal_price_increment",
        "lower than the minimum": "order_qty_below_exchange_min",
        "order crosses book": "post_only_rejected_maker",
        "only post-only orders and cancels are allowed": "terminal_pm_post_only_mode",
        "invalid. duplicated": "terminal_duplicate_order",
        "fok orders are fully filled or killed": "fok_rejected_cancelled",
        "fok orders are filled or killed": "fok_rejected_cancelled",
        "no orders found to match with fak order": "terminal_fak_unfilled",
        "there are no matching orders": "terminal_no_liquidity",
        "market is not yet ready to process new orders": "terminal_market_unavailable",
        "order canceled in the ctf exchange contract": "terminal_pm_contract_cancel",
        "order match delayed due to market conditions": "terminal_pm_match_delayed",
        "order timed out": "terminal_pm_order_timeout",
        "trading is currently disabled": "terminal_exchange_paused",
        "invalid expiration": "terminal_invalid_expiration",
        "the trade contains rounding issues": "terminal_qty_increment",
        "discrepancy greater than allowed": "terminal_price_limit",
    },
}

_COMMON_PHRASES = {
    "insufficient margin": "order_failed_insufficient_margin",
    "insufficient balance": "order_failed_insufficient_balance",
    "insufficient funds": "order_failed_insufficient_funds",
    "too many requests": "terminal_rate_limit",
    "connection reset": "terminal_connection_failed",
    "connection refused": "terminal_connection_failed",
    "connect timeout": "terminal_connection_failed",
    "connection error": "terminal_connection_failed",
    "failed to establish a new connection": "terminal_connection_failed",
    "read timed out": "terminal_request_timeout",
    "request timed out": "terminal_request_timeout",
    "service unavailable": "terminal_exchange_unavailable",
}


def venue_id(exchange):
    value = str(exchange or "").strip().lower()
    return {"bn": "binance", "hl": "hyperliquid", "gate": "gateio"}.get(value, value)


def describe_order_error(exchange, error):
    exchange = venue_id(exchange)
    text = str(error or "").strip().lower()
    if not text:
        return ""
    if is_auth_failure(exchange, error):
        return _key("exchange_auth_failed")
    codes = _SUBMISSION_CODES.get(exchange, {})
    for code in (text, str(getattr(error, "code", "")).lower(), *_CODE_FIELD.findall(text)):
        if code in codes:
            return _key(codes[code])
    if exchange == "polymarket" and re.search(r"\b(?:status_code|status)['\"]?\s*[:=]\s*425\b", text):
        return _key("terminal_matching_engine_restart")
    if exchange == "polymarket" and re.search(r"\border\s+(?:\S+\s+)?crosses (?:the )?book\b", text):
        return _key("post_only_rejected_maker")
    for phrases in (_EXCHANGE_PHRASES.get(exchange, {}), _COMMON_PHRASES):
        for phrase, reason in phrases.items():
            if phrase in text:
                return _key(reason)
    return ""


def describe_terminal_order(exchange, snapshot, *, partial=False):
    exchange = venue_id(exchange)
    reasons = _ORDER_REASONS.get(exchange, {})
    info = snapshot.get("info")
    info = info if isinstance(info, dict) else {}
    for row in (info, snapshot):
        candidates = []
        if exchange == "okx":
            candidates.append(f"cancel:{row.get('cancelSource', row.get('cancel_source', ''))}")
        if exchange == "binance":
            candidates.append(f"expiry:{row.get('er', '')}")
            candidates.extend((row.get("eR"), row.get("X")))
        if exchange == "gateio":
            finish = row.get("finish_as") or row.get("finishAs")
            candidates.extend((f"finish:{finish}", finish))
        if exchange == "bybit":
            candidates.extend((row.get("rejectReason"), row.get("cancelType")))
        if exchange == "bitget":
            candidates.append(row.get("cancelSource"))
        candidates.extend(row.get(key) for key in (
            "terminal_reason", "cancelReason", "cancel_reason", "rejectReason", "exchange_status",
            "raw_status", "orderStatus", "state", "status",
        ))
        for value in candidates:
            reason = reasons.get(str(value or "").strip().lower())
            if reason in {"terminal_ioc_remainder", "terminal_tif_unfilled", "terminal_order_expired"}:
                tif = str(snapshot.get("time_in_force") or row.get("timeInForce") or row.get("f") or "").upper()
                if not partial and (reason == "terminal_ioc_remainder" or tif == "IOC"):
                    return _key("ioc_not_filled_auto_cancelled")
                if not partial and tif == "FOK" and reason != "terminal_ioc_remainder":
                    return _key("fok_not_fully_filled_cancelled")
            if reason:
                return _key(reason)
    for row in (info, snapshot):
        for field in (
            "terminal_reason", "cancelReason", "cancel_reason", "reason", "error", "errorMsg",
            "cancelSourceReason", "cancelReasonDesc", "failReason", "rm",
        ):
            value = row.get(field)
            if frontend_i18n_key(value):
                return value
            if message := describe_order_error(exchange, value):
                return message
    return ""


def terminal_order_reason_before_cancel(exchange, snapshot, *, partial):
    reason = describe_terminal_order(exchange, snapshot, partial=partial)
    if reason in {
        _key("terminal_external_user_cancel"), _key("terminal_mmp_user_cancel"),
        _key("exchange_order_external_cancelled"),
    }:
        return ""
    return reason
