import json
import re

from main_app.frontend_i18n import frontend_i18n as fi18n

from strategies.alert_modules.constants import (
    ALERT_COMPOSITE_ARITHMETIC_UNSUPPORTED_SOURCE_MODES,
    ALERT_PM_PRICE_SCALE,
    ALERT_TERMINAL_STATUSES,
)


def alert_is_terminal_status(status):
    return str(status or '').strip().upper() in ALERT_TERMINAL_STATUSES


def alert_get_child_short_id(task_id):
    return str(task_id or '').strip()[-6:] or '------'


def alert_parse_composite_formula_tokens(raw_tokens, alert_mode):
    mode = str(alert_mode or '').strip().upper()
    if mode not in {'COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC'}:
        return []

    arithmetic_operators = {'+', '-', '*', '/', '^', '|', '(', ')'}
    parsed = raw_tokens
    if isinstance(raw_tokens, str):
        text = raw_tokens.strip()
        parsed = json.loads(text) if text else []

    if not isinstance(parsed, list):
        raise ValueError(fi18n("ui.backend.text.alert_composite_formula_params_invalid"))

    normalized = []
    for token in parsed:
        token_type = str((token or {}).get('type') or '').strip().upper()
        if token_type == 'REF':
            task_ref = str((token or {}).get('taskId') or (token or {}).get('task_id') or '').strip()
            if not task_ref:
                raise ValueError(fi18n("ui.backend.text.alert_composite_empty_alert_ref"))
            normalized.append({'type': 'REF', 'task_id': task_ref})
            continue
        if token_type in {'OP', 'TEXT'}:
            raw_value = str((token or {}).get('value') or '')
            if not raw_value:
                raise ValueError(fi18n("ui.backend.text.alert_composite_empty_text_token"))
            if mode == 'COMPOSITE_LOGIC':
                compact_value = re.sub(r'\s+', '', raw_value)
                logic_tokens = re.findall(r'&&|\|\||[!()]', compact_value)
                if ''.join(logic_tokens) != compact_value:
                    raise ValueError(fi18n("ui.backend.text.alert_composite_logic_supported_tokens"))
                if not logic_tokens:
                    continue
                for logic_token in logic_tokens:
                    normalized.append({'type': 'TEXT', 'value': logic_token})
            else:
                value = raw_value.strip()
                if token_type == 'OP':
                    if value not in arithmetic_operators:
                        raise ValueError(
                            fi18n(
                                "ui.backend.text.alert_composite_operator_unsupported",
                                {"p0": value or "?"},
                            )
                        )
                elif not re.match(r'^[0-9.+\-*/^()|]+$', value):
                    raise ValueError(
                        fi18n(
                            "ui.backend.text.alert_composite_arithmetic_text_invalid",
                            {"p0": value},
                        )
                    )
                normalized.append({'type': 'TEXT', 'value': value})
            continue
        raise ValueError(fi18n("ui.backend.text.alert_composite_token_type_invalid"))

    if not normalized:
        raise ValueError(fi18n("ui.backend.text.alert_composite_formula_empty"))
    return normalized


def alert_collect_composite_ref_ids(tokens):
    ordered_ids = []
    seen = set()
    for token in tokens:
        if token.get('type') != 'REF':
            continue
        task_ref = str(token.get('task_id') or '').strip()
        if not task_ref or task_ref in seen:
            continue
        seen.add(task_ref)
        ordered_ids.append(task_ref)
    return ordered_ids


def alert_validate_composite_sources(task_id, tasks_db, alert_mode, ref_ids):
    if not ref_ids:
        raise ValueError(fi18n("ui.backend.text.alert_composite_ref_required"))

    for ref_id in ref_ids:
        if str(ref_id or '').strip() == str(task_id or '').strip():
            raise ValueError(fi18n("ui.backend.text.alert_composite_cannot_ref_self"))

        child_task = tasks_db.get(ref_id)
        child_strategy_name = str((child_task or {}).get('strategy_name') or '').strip().lower()
        if not isinstance(child_task, dict) or child_strategy_name != 'alert':
            raise ValueError(
                fi18n(
                    "ui.backend.text.alert_composite_ref_not_found",
                    {"p0": alert_get_child_short_id(ref_id)},
                )
            )

        child_status = str(child_task.get('status') or '').strip().upper()
        if alert_is_terminal_status(child_status):
            raise ValueError(
                fi18n(
                    "ui.backend.text.alert_composite_ref_ended",
                    {"p0": alert_get_child_short_id(ref_id), "p1": child_status},
                )
            )

        child_mode = str(
            child_task.get('alertMode')
            or child_task.get('alert_mode')
            or child_task.get('pmAlertMode')
            or child_task.get('pm_alert_mode')
            or child_task.get('params', {}).get('alertMode')
            or child_task.get('params', {}).get('alert_mode')
            or child_task.get('params', {}).get('pmAlertMode')
            or child_task.get('params', {}).get('pm_alert_mode')
            or 'SINGLE'
        ).strip().upper()

        if (
            str(alert_mode or '').strip().upper() == 'COMPOSITE_ARITHMETIC'
            and child_mode in ALERT_COMPOSITE_ARITHMETIC_UNSUPPORTED_SOURCE_MODES
        ):
            raise ValueError(
                fi18n(
                    "ui.backend.text.alert_composite_arithmetic_ref_type_unsupported",
                    {"p0": alert_get_child_short_id(ref_id), "p1": child_mode},
                )
            )

        for other_task_id, other_task in (tasks_db or {}).items():
            normalized_other_task_id = str(other_task_id or '').strip()
            if not normalized_other_task_id or normalized_other_task_id == str(task_id or '').strip():
                continue
            other_strategy_name = str((other_task or {}).get('strategy_name') or '').strip().lower()
            if not isinstance(other_task, dict) or other_strategy_name != 'alert':
                continue
            other_status = str(other_task.get('status') or '').strip().upper()
            if alert_is_terminal_status(other_status):
                continue
            other_mode = str(
                other_task.get('params', {}).get('alertMode')
                or other_task.get('params', {}).get('alert_mode')
                or 'SINGLE'
            ).strip().upper()
            if other_mode not in {'COMPOSITE_ARITHMETIC', 'COMPOSITE_LOGIC'}:
                continue
            try:
                other_tokens = alert_parse_composite_formula_tokens(
                    other_task.get('params', {}).get('compositeFormulaTokens')
                    or other_task.get('params', {}).get('composite_formula_tokens')
                    or [],
                    other_mode,
                )
            except Exception:
                continue
            if str(ref_id or '').strip() in alert_collect_composite_ref_ids(other_tokens):
                raise ValueError(
                    fi18n(
                        "ui.backend.text.alert_composite_ref_already_child",
                        {"p0": alert_get_child_short_id(ref_id)},
                    )
                )


def alert_extract_child_numeric_value(task):
    params = task.get('params', {}) or {}
    stats = task.get('realtime_stats', {}) or {}
    mode = str(params.get('alertMode') or params.get('alert_mode') or 'SINGLE').strip().upper()
    if mode in {'AVERAGE', 'PM_AVERAGE'} and not stats.get('average_sample_count'):
        return None
    if mode in {'PM_PRICE', 'PM_AVERAGE'}:
        value = stats.get('current')
        try:
            return float(value) * ALERT_PM_PRICE_SCALE
        except (TypeError, ValueError):
            return None
    if mode == 'PM_VOLATILITY':
        return None
    if mode == 'TIMER':
        value = stats.get('timer_remaining')
    else:
        value = stats.get('current')

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def alert_extract_child_logic_value(task):
    trigger_signal = task.get('trigger_signal') is True
    stats = task.get('realtime_stats', {}) or {}
    try:
        trigger_count = int(float(stats.get('trigger_count') or 0))
    except (TypeError, ValueError):
        trigger_count = 0
    return 1 if trigger_signal or trigger_count > 0 else 0


def alert_build_composite_arithmetic_eval_str(tokens, value_map):
    expr_parts = []
    abs_depth = 0
    prev_token_type = 'START'

    def can_open_absolute():
        return prev_token_type in {'START', 'OPERATOR', 'OPEN_PAREN', 'OPEN_ABS'}

    def append_text_segment(text):
        nonlocal abs_depth, prev_token_type
        for char in str(text or ''):
            if char.isspace():
                expr_parts.append(char)
                continue
            if char.isdigit() or char == '.':
                expr_parts.append(char)
                prev_token_type = 'OPERAND'
                continue
            if char == '|':
                if can_open_absolute():
                    expr_parts.append('abs(')
                    abs_depth += 1
                    prev_token_type = 'OPEN_ABS'
                else:
                    if abs_depth <= 0:
                        raise ValueError(fi18n("ui.backend.text.alert_arithmetic_abs_separator_mismatch"))
                    expr_parts.append(')')
                    abs_depth -= 1
                    prev_token_type = 'CLOSE_ABS'
                continue
            if char == '(':
                expr_parts.append(char)
                prev_token_type = 'OPEN_PAREN'
                continue
            if char == ')':
                expr_parts.append(char)
                prev_token_type = 'CLOSE_PAREN'
                continue
            if char in {'+', '-', '*', '/', '^'}:
                expr_parts.append('**' if char == '^' else char)
                prev_token_type = 'OPERATOR'
                continue
            raise ValueError(fi18n("ui.backend.text.alert_arithmetic_formula_invalid_chars"))

    for token in tokens:
        if token.get('type') == 'REF':
            task_ref = str(token.get('task_id') or '').strip()
            if task_ref not in value_map:
                raise ValueError(
                    fi18n(
                        "ui.backend.text.alert_arithmetic_child_value_missing",
                        {"p0": alert_get_child_short_id(task_ref)},
                    )
                )
            expr_parts.append(f'({repr(float(value_map[task_ref]))})')
            prev_token_type = 'OPERAND'
            continue
        append_text_segment(token.get('value') or '')

    if abs_depth > 0:
        raise ValueError(fi18n("ui.backend.text.alert_arithmetic_abs_separator_mismatch"))
    return ''.join(expr_parts)


def alert_evaluate_composite_arithmetic(tokens, value_map):
    eval_str = alert_build_composite_arithmetic_eval_str(tokens, value_map)
    if not re.match(r'^[0-9\.\+\-\*\/\(\)\sEeabs]+$', eval_str):
        raise ValueError(fi18n("ui.backend.text.alert_arithmetic_formula_invalid_chars"))
    return float(eval(eval_str, {"__builtins__": None}, {"abs": abs}))


def alert_evaluate_composite_logic(tokens, value_map):
    normalized_tokens = []
    for token in tokens:
        if token.get('type') == 'REF':
            task_ref = str(token.get('task_id') or '').strip()
            if task_ref not in value_map:
                raise ValueError(
                    fi18n(
                        "ui.backend.text.alert_logic_child_value_missing",
                        {"p0": alert_get_child_short_id(task_ref)},
                    )
                )
            normalized_tokens.append(('NUM', 1 if value_map[task_ref] else 0))
        else:
            value = str(token.get('value') or '').strip()
            normalized_tokens.append((value, value))

    pos = 0

    def parse_or():
        nonlocal pos
        current = parse_and()
        while pos < len(normalized_tokens) and normalized_tokens[pos][0] == '||':
            pos += 1
            right = parse_and()
            current = 1 if current or right else 0
        return current

    def parse_and():
        nonlocal pos
        current = parse_unary()
        while pos < len(normalized_tokens) and normalized_tokens[pos][0] == '&&':
            pos += 1
            right = parse_unary()
            current = 1 if current and right else 0
        return current

    def parse_unary():
        nonlocal pos
        if pos >= len(normalized_tokens):
            raise ValueError(fi18n("ui.backend.text.alert_logic_expression_missing"))

        token_type, token_value = normalized_tokens[pos]
        if token_type == '!':
            pos += 1
            return 0 if parse_unary() else 1
        if token_type == '(':
            pos += 1
            inner = parse_or()
            if pos >= len(normalized_tokens) or normalized_tokens[pos][0] != ')':
                raise ValueError(fi18n("ui.backend.text.alert_logic_parentheses_mismatch"))
            pos += 1
            return inner
        if token_type == 'NUM':
            pos += 1
            return 1 if token_value else 0
        raise ValueError(fi18n("ui.backend.text.alert_logic_syntax_error"))

    result = parse_or()
    if pos != len(normalized_tokens):
        raise ValueError(fi18n("ui.backend.text.alert_logic_extra_token"))
    return 1 if result else 0
