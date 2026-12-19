"""Read and update the backend log language."""

import asyncio
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from exchanges.utils import dlog
from main_app import log_language
from main_app.log_text import log_message


_update_lock = asyncio.Lock()


def build_response():
    return {"language": log_language.get_log_language()}


async def update_settings(language):
    if language not in {"en", "zh"}:
        raise ValueError("invalid_log_language")
    async with _update_lock:
        previous = log_language.get_log_language()
        if language != previous:
            path = log_language.SETTINGS_PATH
            path.parent.mkdir(parents=True, exist_ok=True)
            file = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
            pending = Path(file.name)
            try:
                with file:
                    json.dump({"language": language}, file)
                pending.replace(path)
            finally:
                pending.unlink(missing_ok=True)
            log_language.set_log_language(language)
            dlog("SETTINGS", log_message("settings.log_language_changed", previous, language))
        return {"language": language}
