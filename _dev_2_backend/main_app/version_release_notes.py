"""Parse localized release notes from installed or downloaded version metadata."""

import re


VERSION_HEADER = re.compile(r"\[([0-9]+\.[0-9]+\.[0-9]+)\]")
COMPONENT_VERSION = re.compile(r"(?:Frontend version|Backend version|前端版本|后端版本) :\s*[0-9]{4}\s*")
LANGUAGES = {
    "# Changelog (English)": "en",
    "# 更新日志 中文": "zh-MY",
}


def parse_release_blocks(text, content_version=None, include_latest_content=False):
    blocks = []
    current_language = None
    block = None

    for line in text.splitlines():
        header = VERSION_HEADER.fullmatch(line.strip())
        if header:
            current_language = None
            version = header.group(1)
            block = None
            if version != "0.0.0":
                block = {
                    "version": version,
                    "version_logs": {},
                    "content_loaded": (include_latest_content and not blocks) or version == content_version,
                }
                blocks.append(block)
            continue

        if block is not None and block["content_loaded"]:
            language = LANGUAGES.get(line.rstrip())
            if language is not None:
                current_language = language
                block["version_logs"][language] = [line]
            elif current_language is not None and not COMPONENT_VERSION.fullmatch(line):
                block["version_logs"][current_language].append(line)

    for block in blocks:
        block["version_logs"] = {
            language: "\n".join(lines) for language, lines in block["version_logs"].items()
        }
    return blocks
