"""Language-independent identities for generated monitor task-group titles."""

from main_app.frontend_i18n import frontend_i18n, parse_frontend_i18n


TASK_GROUP_TITLE_KEY = "ui.backend.text.monitor_task_group_title"


def task_group_title_number(title):
    payload = parse_frontend_i18n(title)
    if not payload or payload.get("key") != TASK_GROUP_TITLE_KEY:
        return None
    number = str((payload.get("params") or {}).get("p0", ""))
    return int(number) if number.isascii() and number.isdigit() and int(number) > 0 else None


def task_group_title_identity(title):
    text = str(title or "").strip()
    number = task_group_title_number(text)
    return frontend_i18n(TASK_GROUP_TITLE_KEY, {"p0": str(number)}) if number is not None else text


def next_task_group_title(titles):
    used = {task_group_title_number(str(title or "").strip()) for title in titles}
    number = 1
    while number in used:
        number += 1
    return frontend_i18n(TASK_GROUP_TITLE_KEY, {"p0": str(number)})
