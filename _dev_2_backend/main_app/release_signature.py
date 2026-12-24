"""Verify the publisher's Minisign manifest with the installed Ed25519 public key."""

import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

REPOSITORY = "Coin-Cock/coincock"
MANIFEST = "coincock-release.json"
SIGNATURE = MANIFEST + ".minisig"
LIMITS = {MANIFEST: 32 << 10, SIGNATURE: 4096}
PUBLIC_KEY = Path(__file__).with_name("release-signing.pub")
TAG = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
COMPONENT = re.compile(r"[0-9]{4}")
HEX = re.compile(r"[a-f0-9]{64}")
ASSET_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")


def release_version(tag):
    match = TAG.fullmatch(tag)
    if not match:
        raise ValueError("INVALID_RELEASE_VERSION")
    return tuple(map(int, match.groups()))


def asset_url(tag, name):
    release_version(tag)
    if not ASSET_NAME.fullmatch(name):
        raise ValueError("INVALID_RELEASE_ASSET")
    return f"https://github.com/{REPOSITORY}/releases/download/{tag}/{name}"


def open_github(url):
    response = urlopen(Request(url, headers={"User-Agent": "CoinCock-Update"}), timeout=25)
    location = urlsplit(response.url)
    if location.scheme != "https" or location.hostname not in {
        "github.com", "api.github.com", "release-assets.githubusercontent.com",
        "objects.githubusercontent.com",
    }:
        response.close()
        raise ValueError("INVALID_RELEASE_HOST")
    return response


def read_bounded(stream, limit):
    content = stream.read(limit + 1)
    if not content or len(content) > limit:
        raise ValueError("INVALID_RELEASE_SIZE")
    return content


def verify_minisign(content, signature, public_key, *, openssl="/usr/bin/openssl"):
    """Check the prehashed Minisign format with OpenSSL's Ed25519 implementation."""
    try:
        comment, key = public_key.splitlines()
        untrusted, envelope, trusted, global_signature = signature.splitlines()
        if not (comment.startswith(b"untrusted comment: ") and untrusted.startswith(b"untrusted comment: ")
                and trusted.startswith(b"trusted comment: ")):
            raise ValueError
        key = base64.b64decode(key, validate=True)
        envelope = base64.b64decode(envelope, validate=True)
        global_signature = base64.b64decode(global_signature, validate=True)
        if (len(key) != 42 or key[:2] != b"Ed" or len(envelope) != 74
                or envelope[:2] != b"ED" or envelope[2:10] != key[2:10]
                or len(global_signature) != 64):
            raise ValueError
    except ValueError as exc:
        raise ValueError("INVALID_RELEASE_SIGNATURE") from exc
    with TemporaryDirectory() as temporary:
        work = Path(temporary)
        # DER SubjectPublicKeyInfo for an RFC 8410 Ed25519 public key.
        (work / "key.der").write_bytes(bytes.fromhex("302a300506032b6570032100") + key[10:])
        signature_bytes = envelope[10:]
        checks = (
            (hashlib.blake2b(content).digest(), signature_bytes),
            (signature_bytes + trusted.removeprefix(b"trusted comment: "), global_signature),
        )
        for message, proof in checks:
            (work / "message").write_bytes(message)
            (work / "signature").write_bytes(proof)
            result = subprocess.run(
                [openssl, "pkeyutl", "-verify", "-pubin", "-keyform", "DER", "-inkey", "key.der",
                 "-rawin", "-in", "message", "-sigfile", "signature"],
                cwd=work, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=10,
            )
            if result.returncode:
                raise ValueError("INVALID_RELEASE_SIGNATURE")


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("INVALID_RELEASE_MANIFEST")
        fields[key] = value
    return fields


def parse_manifest(content, tag):
    release_version(tag)
    document = json.loads(content, object_pairs_hook=unique_fields)
    if (type(document) is not dict or set(document) !=
            {"schema", "tag", "commit", "frontend_version", "backend_version", "assets"}
            or type(document["schema"]) is not int or document["schema"] != 1 or document["tag"] != tag
            or type(document["commit"]) is not str or not HEX.fullmatch(document["commit"])
            or any(type(document[component]) is not str or not COMPONENT.fullmatch(document[component])
                   for component in ("frontend_version", "backend_version"))
            or type(document["assets"]) is not dict or not document["assets"]):
        raise ValueError("INVALID_RELEASE_MANIFEST")
    for name, asset in document["assets"].items():
        if (not ASSET_NAME.fullmatch(name) or type(asset) is not dict or set(asset) != {"size", "sha256"}
                or type(asset["size"]) is not int or asset["size"] <= 0
                or type(asset["sha256"]) is not str or not HEX.fullmatch(asset["sha256"])):
            raise ValueError("INVALID_RELEASE_ASSET")
    return document


def verify_manifest(content, signature, tag):
    if not 0 < len(content) <= LIMITS[MANIFEST] or not 0 < len(signature) <= LIMITS[SIGNATURE]:
        raise ValueError("INVALID_RELEASE_SIGNATURE")
    verify_minisign(content, signature, PUBLIC_KEY.read_bytes())
    return parse_manifest(content, tag)


def fetch_manifest(tag):
    files = {}
    for name, limit in LIMITS.items():
        try:
            with open_github(asset_url(tag, name)) as response:
                files[name] = read_bounded(response, limit)
        except HTTPError as exc:
            if exc.code == 404:
                raise ValueError("INVALID_RELEASE_SIGNATURE") from exc
            raise
    return verify_manifest(files[MANIFEST], files[SIGNATURE], tag), files


def verify_stream(stream, asset, limit, output=None):
    size = 0
    checksum = hashlib.sha256()
    while chunk := stream.read(256 * 1024):
        size += len(chunk)
        if size > limit or size > asset["size"]:
            raise ValueError("RELEASE_ASSET_TOO_LARGE")
        checksum.update(chunk)
        if output is not None:
            output.write(chunk)
    if size != asset["size"] or checksum.hexdigest() != asset["sha256"]:
        raise ValueError("RELEASE_ASSET_VERIFICATION_FAILED")


def verify_local(stream, asset, limit):
    verify_stream(stream, asset, limit)
    stream.seek(0)
