"""Collect the final release assets before the publisher reviews the draft."""

import json
from pathlib import Path
import sys

from build_server_bundle import digest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "_dev_2_backend/main_app"))
from release_signature import MANIFEST, parse_manifest


def build(output, tag, commit, names):
    document = {
        "schema": 1, "tag": tag, "commit": commit,
        "frontend_version": (ROOT / "_dev_1_frontend/version_frontend (Only For Release)").read_text(encoding="utf-8").strip(),
        "backend_version": (ROOT / "_dev_2_backend/version_backend (Only For Release)").read_text(encoding="utf-8").strip(),
        "assets": {name: digest(output / name) for name in names},
    }
    content = (json.dumps(document, sort_keys=True, indent=2) + "\n").encode("utf-8")
    parse_manifest(content, tag)
    (output / MANIFEST).write_bytes(content)


if __name__ == "__main__":
    directory, tag, commit, *assets = sys.argv[1:]
    build(Path(directory), tag, commit, assets)
