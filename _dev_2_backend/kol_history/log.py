import json

from exchanges.utils import dlog
from main_app.log_text import log_message


def kol_log(event, *fields):
    dlog("KOL", log_message("kol_history." + event, *fields))


def log_value(value):
    return json.dumps(value, ensure_ascii=False)


def kol_label(kol_id, alias=""):
    return "{} [{}]".format(log_value(alias) if alias else log_message("kol_history.unnamed"), kol_id)
