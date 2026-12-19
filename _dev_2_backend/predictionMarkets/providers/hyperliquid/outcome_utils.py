from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from urllib.parse import unquote, urlparse


RAW_OUTCOME_ASSET_OFFSET = 100_000_000
HL_MAINNET_HOSTS = {"app.hyperliquid.xyz"}
HL_TESTNET_HOSTS = {"app.hyperliquid-testnet.xyz"}
HL_SELECTOR_KIND_BY_TOKEN = {
    "below": "below",
    "under": "below",
    "less": "below",
    "lower": "below",
    "above": "above",
    "over": "above",
    "greater": "above",
    "higher": "above",
    "exactly": "exactly",
    "exact": "exactly",
    "equal": "exactly",
    "equals": "exactly",
    "at": "exactly",
    "between": "between",
    "range": "between",
}
HL_MONTH_TO_NUMBER = {
    "jan": "01",
    "january": "01",
    "feb": "02",
    "february": "02",
    "mar": "03",
    "march": "03",
    "apr": "04",
    "april": "04",
    "may": "05",
    "jun": "06",
    "june": "06",
    "jul": "07",
    "july": "07",
    "aug": "08",
    "august": "08",
    "sep": "09",
    "sept": "09",
    "september": "09",
    "oct": "10",
    "october": "10",
    "nov": "11",
    "november": "11",
    "dec": "12",
    "december": "12",
}
HL_NUMBER_TO_MONTH = {value: key for key, value in HL_MONTH_TO_NUMBER.items() if len(key) == 3}


def normalize_text(value: Any) -> str:
    return str(value or "").strip()


def slugify_text(value: Any) -> str:
    text = unquote(str(value or "")).strip().lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", "-", text)
    text = re.sub(r"-+", "-", text)
    return text.strip("-")


def slug_tokens(value: Any) -> List[str]:
    return [item for item in slugify_text(value).split("-") if item]


def normalize_number_text(value: Any) -> str:
    text = normalize_text(value).replace(",", "")
    text = re.sub(r"\.0+$", "", text)
    text = re.sub(r"(\.\d*?)0+$", r"\1", text)
    return text.rstrip(".")


def parse_description_fields(description: Any) -> Dict[str, str]:
    fields: Dict[str, str] = {}
    for part in str(description or "").split("|"):
        normalized = str(part or "").strip()
        if normalized.startswith("metadata="):
            normalized = normalized[len("metadata=") :]
        raw_key, *value_parts = normalized.split(":")
        key = normalize_text(raw_key)
        if not key or not value_parts:
            continue
        fields[key] = normalize_text(":".join(value_parts))
    return fields


def parse_number_list(value: Any) -> List[str]:
    return [normalize_number_text(item) for item in normalize_text(value).split(",") if normalize_number_text(item)]


def build_class_label(class_name: str) -> str:
    if class_name == "priceBucket":
        return "price bucket"
    if class_name == "priceBinary":
        return "price binary"
    return normalize_text(class_name)


def build_question_title(fields: Dict[str, str], question: dict) -> str:
    parts = [
        normalize_text(fields.get("underlying")).upper(),
        build_class_label(normalize_text(fields.get("class"))),
        normalize_text(fields.get("expiry")),
    ]
    return " ".join([part for part in parts if part]) or normalize_text(question.get("name"))


def normalize_selector_kind(value: Any) -> str:
    return HL_SELECTOR_KIND_BY_TOKEN.get(slugify_text(value), "")


def extract_selector_from_label(label: Any) -> Optional[dict]:
    match = re.search(r"\b([a-z]+)\s+(\d+(?:\.\d+)?)", normalize_text(label), re.I)
    if not match:
        return None
    kind = normalize_selector_kind(match.group(1))
    if not kind or kind == "between":
        return None
    return {"kind": kind, "values": [normalize_number_text(match.group(2))], "label": normalize_text(label)}


def build_outcome_selector(fields: Dict[str, str], outcome_position: int, outcome: dict) -> dict:
    if outcome_position < 0:
        return {
            "kind": "fallback",
            "values": [slugify_text(outcome.get("name"))],
            "label": normalize_text(outcome.get("name")),
        }
    thresholds = parse_number_list(fields.get("priceThresholds"))
    if fields.get("class") == "priceBucket" and thresholds:
        if outcome_position <= 0:
            return {"kind": "below", "values": [thresholds[0]], "label": f"below {thresholds[0]}"}
        if outcome_position >= len(thresholds):
            return {"kind": "above", "values": [thresholds[-1]], "label": f"above {thresholds[-1]}"}
        return {
            "kind": "between",
            "values": [thresholds[outcome_position - 1], thresholds[outcome_position]],
            "label": f"between {thresholds[outcome_position - 1]} and {thresholds[outcome_position]}",
        }
    target_price = normalize_number_text(fields.get("targetPrice"))
    if fields.get("class") == "priceBinary" and target_price:
        return {"kind": "target", "values": [target_price], "label": f"target {target_price}"}
    label_selector = extract_selector_from_label(outcome.get("name"))
    if label_selector:
        return label_selector
    return {
        "kind": "named" if fields.get("class") else "",
        "values": [slugify_text(outcome.get("name"))],
        "label": normalize_text(outcome.get("name")),
    }


def build_class_slug_alias(class_name: str) -> str:
    if class_name == "priceBucket":
        return "price range"
    if class_name == "priceBinary":
        return "price binary"
    return normalize_text(class_name)


def build_expiry_slug_parts(expiry: Any) -> List[str]:
    expiry_text = normalize_text(expiry)
    match = re.match(r"^(\d{4})(\d{2})(\d{2})-(\d{4})$", expiry_text)
    if not match:
        return slug_tokens(expiry_text)
    _, month, day, hhmm = match.groups()
    return [f"{month}{day}-{hhmm}", HL_NUMBER_TO_MONTH.get(month, month), str(int(day)), hhmm]


def build_number_variants(value: Any) -> List[str]:
    normalized = normalize_number_text(value)
    if not normalized:
        return []
    variants = [normalized]
    if "." in normalized:
        variants.append(normalized.replace(".", ""))
    return list(dict.fromkeys(variants))


def build_selector_value_variants(values: Any) -> List[List[str]]:
    return [build_number_variants(value) for value in values or []]


def normalize_outcome_side(row: dict) -> str:
    raw = normalize_text(row.get("outcome_label_raw") or row.get("outcome_label_display")).upper()
    if raw in {"YES", "Y"}:
        return "yes"
    if raw in {"NO", "N"}:
        return "no"
    try:
        return "no" if int(row.get("side_index", row.get("outcome_index", 0))) == 1 else "yes"
    except Exception:
        return "yes"


def build_outcome_rows(payload: dict, environment: str = "mainnet") -> List[Dict[str, Any]]:
    outcome_meta = payload.get("outcome_meta") if isinstance(payload.get("outcome_meta"), dict) else payload
    raw_outcomes = outcome_meta.get("outcomes") if isinstance(outcome_meta, dict) else []
    raw_questions = outcome_meta.get("questions") if isinstance(outcome_meta, dict) else []
    outcomes_by_id: Dict[int, dict] = {}
    for outcome in raw_outcomes or []:
        try:
            outcomes_by_id[int(outcome.get("outcome"))] = outcome
        except Exception:
            continue

    rows: List[Dict[str, Any]] = []
    grouped_ids = set()

    def append_rows(fields: dict, question_title: str, selector: dict, outcome: dict) -> None:
        try:
            outcome_id = int(outcome.get("outcome"))
        except Exception:
            return
        class_name = normalize_text(fields.get("class"))
        underlying = normalize_text(fields.get("underlying")).upper()
        expiry = normalize_text(fields.get("expiry"))
        outcome_segment = normalize_text(selector.get("label"))
        fallback_name = normalize_text(outcome.get("name"))
        label_parts = []
        for item in (question_title, outcome_segment):
            item = normalize_text(item)
            if item and item not in label_parts:
                label_parts.append(item)
        market_label = " ".join(label_parts) or fallback_name
        market_group = normalize_text(question_title) or outcome_segment or fallback_name
        market_option = outcome_segment if question_title and outcome_segment and question_title != outcome_segment else ""
        for side_index, side_spec in enumerate(outcome.get("sideSpecs") or []):
            side_name = normalize_text(side_spec.get("name") if isinstance(side_spec, dict) else "")
            if not side_name:
                continue
            encoding = outcome_id * 10 + side_index
            search_slug = slugify_text(
                " ".join(
                    [
                        question_title,
                        underlying,
                        build_class_slug_alias(class_name),
                        *build_expiry_slug_parts(expiry),
                        outcome_segment,
                        fallback_name,
                        side_name,
                    ]
                )
            )
            raw_asset_id = str(RAW_OUTCOME_ASSET_OFFSET + encoding)
            row = {
                "provider_id": "hyperliquid",
                "exchange": "hyperliquid",
                "environment": environment,
                "market_label_display": market_label,
                "market_group_label": market_group,
                "market_option_label": market_option,
                "market_question": market_label,
                "event_title": market_label,
                "market_slug": f"{environment}-{outcome_id}",
                "event_slug": f"{environment}-{outcome_id}",
                "class_name": class_name,
                "underlying": underlying,
                "expiry": expiry,
                "selector_kind": normalize_text(selector.get("kind")),
                "selector_values": [normalize_number_text(item) or slugify_text(item) for item in selector.get("values") or []],
                "selector_value_variants": build_selector_value_variants(selector.get("values") or []),
                "side_slug": slugify_text(side_name),
                "search_slug": search_slug,
                "search_tokens": list(dict.fromkeys(slug_tokens(search_slug))),
                "outcome_label_display": side_name,
                "outcome_label_raw": side_name,
                "outcome_id": outcome_id,
                "side_index": side_index,
                "outcome_index": side_index,
                "raw_asset_id": raw_asset_id,
                "token_id": raw_asset_id,
                "trade_coin": f"#{encoding}",
                "balance_coin": f"+{encoding}",
                "asset_id": raw_asset_id,
                "encoding": encoding,
            }
            row["_outcome_side"] = normalize_outcome_side(row)
            row["_hl_unit_key"] = f"{environment}-{outcome_id}"
            rows.append(row)

    for question in raw_questions or []:
        if not isinstance(question, dict):
            continue
        fields = parse_description_fields(question.get("description"))
        question_title = build_question_title(fields, question)
        question_outcomes = []
        try:
            fallback_id = int(question.get("fallbackOutcome"))
            question_outcomes.append((fallback_id, -1))
        except Exception:
            pass
        for index, raw_outcome_id in enumerate(question.get("namedOutcomes") or []):
            try:
                question_outcomes.append((int(raw_outcome_id), index))
            except Exception:
                continue
        for outcome_id, outcome_position in question_outcomes:
            outcome = outcomes_by_id.get(outcome_id)
            if not outcome:
                continue
            grouped_ids.add(outcome_id)
            append_rows(fields, question_title, build_outcome_selector(fields, outcome_position, outcome), outcome)

    for outcome in raw_outcomes or []:
        if not isinstance(outcome, dict):
            continue
        try:
            outcome_id = int(outcome.get("outcome"))
        except Exception:
            continue
        if outcome_id in grouped_ids:
            continue
        fields = parse_description_fields(outcome.get("description"))
        question_title = build_question_title(fields, outcome) if any(fields.get(key) for key in ("class", "underlying", "expiry")) else ""
        append_rows(fields, question_title, build_outcome_selector(fields, 0, outcome), outcome)
    return rows


def parse_identifier_input(raw_value: Any) -> Dict[str, str]:
    identifier = normalize_text(raw_value)
    if not identifier:
        return {"slug": "", "raw_asset_id": "", "environment": ""}
    if identifier.isdigit():
        return {"slug": "", "raw_asset_id": identifier, "environment": ""}
    if identifier.lower().startswith(("http://", "https://")):
        try:
            parsed = urlparse(identifier)
            host = parsed.hostname.lower() if parsed.hostname else ""
            environment = "testnet" if host in HL_TESTNET_HOSTS else "mainnet" if host in HL_MAINNET_HOSTS else ""
            parts = [unquote(part).strip() for part in parsed.path.split("/") if unquote(part).strip()]
            slug = slugify_text(parts[-1]) if parts and parts[0].lower() == "trade" else ""
            return {"slug": slug, "raw_asset_id": "", "environment": environment}
        except Exception:
            return {"slug": slugify_text(identifier), "raw_asset_id": "", "environment": ""}
    return {"slug": slugify_text(identifier), "raw_asset_id": "", "environment": ""}

