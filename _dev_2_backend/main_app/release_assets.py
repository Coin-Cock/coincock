"""Read CoinCock release metadata and verify GitHub release assets."""

import json
import re
import time
from pathlib import Path

from main_app.apple_web_release import ASSET as APPLE_WEB_ASSET
from main_app.release_signature import (REPOSITORY, asset_url, fetch_manifest, open_github,
                                        read_bounded, verify_stream)
FRONTEND_ASSETS = (
    "coincock-frontend-windows-x64.exe",
    "coincock-frontend-macos-arm64.dmg",
    "coincock-frontend-linux-x64.AppImage",
)
MOBILE_ASSETS = {
    "android": "coincock-frontend-android.apk",
}
BACKEND_ASSET = "coincock-backend-ubuntu.tar.gz"
SERVER_ASSETS = {
    "coincock-server-ubuntu.tar.gz": 8 << 20,
    "coincock-server-manifest.json": 16 << 10,
    "coincock-server-attestation.jsonl": 1 << 20,
}
METADATA_ASSET = "coincock-version-release.txt"
BACKEND_VERSION = "version_backend (Only For Release)"
VERSION_PATTERN = re.compile(r"v?([0-9]+)\.([0-9]+)\.([0-9]+)")
COMPONENT_PATTERN = re.compile(r"[0-9]{4}")
METADATA_LIMIT = 2 * 1024 * 1024
BACKEND_LIMIT = 256 * 1024 * 1024
_cached = None


def version_tuple(value):
    match = VERSION_PATTERN.fullmatch(value)
    if not match:
        raise ValueError("INVALID_RELEASE_VERSION")
    return tuple(map(int, match.groups()))


def read_component(value):
    if not COMPONENT_PATTERN.fullmatch(value):
        raise ValueError("INVALID_COMPONENT_VERSION")
    return int(value)


def read_backend_version():
    return (Path(__file__).resolve().parents[1] / BACKEND_VERSION).read_text(encoding="utf-8").strip()


def parse_metadata(data):
    text = data.decode("utf-8-sig")
    blocks = re.split(r"^\[([0-9]+\.[0-9]+\.[0-9]+)\][ \t]*\r?$", text, flags=re.M)
    for version, body in zip(blocks[1::2], blocks[2::2]):
        if version == "0.0.0":
            continue
        frontend = re.search(r"^Frontend version :[ \t]*([0-9]{4})[ \t]*\r?$", body, re.M)
        backend = re.search(r"^Backend version :[ \t]*([0-9]{4})[ \t]*\r?$", body, re.M)
        if frontend and backend:
            return version, frontend[1], backend[1]
        break
    raise ValueError("INVALID_RELEASE_METADATA")


def verified_asset(asset, output, limit):
    with open_github(asset["url"]) as response:
        verify_stream(response, asset, limit, output)


def latest_release():
    global _cached
    from io import BytesIO

    now = time.monotonic()
    if _cached is not None and now - _cached[0] < 60:
        return _cached[1]
    with open_github(f"https://api.github.com/repos/{REPOSITORY}/releases/latest") as response:
        document = json.loads(read_bounded(response, METADATA_LIMIT))
    tag = document["tag_name"]
    version_tuple(tag)
    if not tag.startswith("v") or document["draft"] or document["prerelease"]:
        raise ValueError("INVALID_RELEASE")
    manifest, proofs = fetch_manifest(tag)
    required_assets = (*FRONTEND_ASSETS, BACKEND_ASSET, METADATA_ASSET, *SERVER_ASSETS,
                       *MOBILE_ASSETS.values(), APPLE_WEB_ASSET)
    if any(name not in manifest["assets"] for name in required_assets):
        raise ValueError("RELEASE_ASSET_MISSING")
    assets = {name: {**manifest["assets"][name], "url": asset_url(tag, name)} for name in required_assets}
    buffer = BytesIO()
    verified_asset(assets[METADATA_ASSET], buffer, METADATA_LIMIT)
    version, frontend, backend = parse_metadata(buffer.getvalue())
    if (tag, frontend, backend) != (f"v{version}", manifest["frontend_version"], manifest["backend_version"]):
        raise ValueError("RELEASE_TAG_MISMATCH")
    release = {
        "tag": tag, "version": version, "frontend_version": frontend,
        "backend_version": backend, "assets": assets, "metadata": buffer.getvalue(), "proofs": proofs,
    }
    _cached = now, release
    return release
