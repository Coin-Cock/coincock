"""X API billing/credit guard helpers for monitor runtime."""

from __future__ import annotations

import json
from typing import Any, Iterable, Optional


TWITTER_MONITOR_CREDIT_INSUFFICIENT_DETAIL = "twitter_monitor_credit_insufficient"


def _twitter_monitor_error_strings(value: Any) -> Iterable[str]:
    if isinstance(value, dict):
        for key in ("type", "title", "detail", "message", "error", "reason"):
            text = str(value.get(key) or "").strip()
            if text:
                yield text
        for nested_key in ("errors", "error", "data", "meta"):
            nested_value = value.get(nested_key)
            if nested_value is not value:
                yield from _twitter_monitor_error_strings(nested_value)
        return
    if isinstance(value, list):
        for item in value:
            yield from _twitter_monitor_error_strings(item)
        return
    if isinstance(value, str):
        text = value.strip()
        if text:
            yield text


def twitter_monitor_extract_error_response(exc: Any) -> tuple[Optional[int], str]:
    status_code = getattr(exc, "status_code", None)
    response_body = str(getattr(exc, "response_body", "") or "")
    response = getattr(exc, "response", None)
    if response is not None:
        status_code = getattr(response, "status_code", status_code)
        if not response_body:
            response_body = str(getattr(response, "text", "") or "")
    try:
        normalized_status_code = int(status_code) if status_code is not None else None
    except (TypeError, ValueError):
        normalized_status_code = None
    return normalized_status_code, response_body


def twitter_monitor_response_indicates_credit_insufficient(
    status_code: Optional[int],
    response_text: Any,
) -> bool:
    text = str(response_text or "").strip()
    payload: Any = None
    if text:
        try:
            payload = json.loads(text)
        except Exception:
            payload = None

    error_texts = list(_twitter_monitor_error_strings(payload)) if payload is not None else []
    if text:
        error_texts.append(text)

    for raw_text in error_texts:
        normalized_text = raw_text.lower()
        if "rate-limit-exceeded" in normalized_text:
            continue
        if "usage-capped" in normalized_text:
            return True
        if "usage cap" in normalized_text and any(
            marker in normalized_text
            for marker in ("reached", "exceeded", "capped", "blocked")
        ):
            return True
        if "payment required" in normalized_text:
            return True
        if "out of credit" in normalized_text or "out of x api credit" in normalized_text:
            return True
        if "credit balance" in normalized_text and any(
            marker in normalized_text
            for marker in ("zero", "negative", "insufficient", "empty", "depleted", "blocked")
        ):
            return True
        if "insufficient" in normalized_text and any(
            marker in normalized_text
            for marker in ("credit", "credits", "balance", "funds")
        ):
            return True
        if "not enough" in normalized_text and any(
            marker in normalized_text
            for marker in ("credit", "credits", "balance", "funds")
        ):
            return True
        if "spending limit" in normalized_text and any(
            marker in normalized_text
            for marker in ("reached", "exceeded", "blocked")
        ):
            return True
    return status_code == 402


def twitter_monitor_error_indicates_credit_insufficient(exc: Any) -> bool:
    status_code, response_body = twitter_monitor_extract_error_response(exc)
    return twitter_monitor_response_indicates_credit_insufficient(status_code, response_body)
