"""Verify a release before giving server files to the privileged installer."""

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import tarfile

from build_server_bundle import BACKEND_NAME, MANIFEST_NAME, METADATA_NAME, SERVER_NAME
from release_signature import LIMITS, MANIFEST, SIGNATURE, verify_local, verify_manifest


PROOF = "coincock-server-attestation.jsonl"
REPOSITORY = "Coin-Cock/coincock"
WORKFLOW = f"{REPOSITORY}/.github/workflows/tauri-windows.yml"
SIZES = {BACKEND_NAME: 256 << 20, SERVER_NAME: 8 << 20, METADATA_NAME: 2 << 20,
         MANIFEST_NAME: 16 << 10, PROOF: 1 << 20, **LIMITS}


def copy_regular(source_directory, name, destination):
    fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=source_directory)
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= SIZES[name]:
            raise ValueError("INVALID_UPDATE_INPUT")
        digest = hashlib.sha256()
        total = 0
        with destination.open("xb") if destination else open(os.devnull, "wb") as target:
            while block := source.read(256 * 1024):
                total += len(block)
                if total > SIZES[name]:
                    raise ValueError("UPDATE_INPUT_TOO_LARGE")
                digest.update(block)
                target.write(block)
        return {"size": total, "sha256": digest.hexdigest()}


def prepare(download, work, verifier, tag, version, emit):
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    root = os.open(download.parent, flags)
    try:
        directory = os.open(download.name, flags, dir_fd=root)
    finally:
        os.close(root)
    try:
        for name in (*LIMITS, MANIFEST_NAME, PROOF):
            copy_regular(directory, name, work / name)
        signed = verify_manifest((work / MANIFEST).read_bytes(), (work / SIGNATURE).read_bytes(), tag)
        if signed["backend_version"] != version:
            raise ValueError("SERVER_RELEASE_MISMATCH")
        for name in (MANIFEST_NAME, PROOF):
            with (work / name).open("rb") as stream:
                verify_local(stream, signed["assets"][name], SIZES[name])
        emit("verifying")
        subprocess.run([
            str(verifier), "attestation", "verify", str(work / MANIFEST_NAME),
            "--bundle", str(work / PROOF), "--repo", REPOSITORY, "--signer-workflow", WORKFLOW,
            "--source-ref", "refs/heads/main", "--deny-self-hosted-runners",
        ], cwd=work, env={"PATH": "/usr/bin:/bin", "HOME": str(work), "GH_NO_UPDATE_NOTIFIER": "1"},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, check=True)
        manifest = json.loads((work / MANIFEST_NAME).read_text(encoding="utf-8"))
        if (manifest["schema"], manifest["tag"], manifest["backend_version"]) != (1, tag, version):
            raise ValueError("SERVER_RELEASE_MISMATCH")
        for name in (BACKEND_NAME, SERVER_NAME, METADATA_NAME):
            copied = copy_regular(directory, name, work / name if name == SERVER_NAME else None)
            if copied != manifest["assets"][name] or copied != signed["assets"][name]:
                raise ValueError("SERVER_RELEASE_DIGEST_MISMATCH")
    finally:
        os.close(directory)
    emit("verified")
    source = work / "server"
    source.mkdir()
    with tarfile.open(work / SERVER_NAME, "r:gz") as archive:
        seen = set()
        total = 0
        for member in archive:
            path = PurePosixPath(member.name)
            total += member.size
            if (not member.isfile() or path.is_absolute() or not path.parts or ".." in path.parts
                    or path in seen or not re.fullmatch(r"[a-zA-Z0-9_. /-]+", member.name)
                    or total > 32 << 20 or len(seen) >= 200):
                raise ValueError("INVALID_SERVER_ARCHIVE")
            seen.add(path)
            target = source.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as payload, target.open("xb") as destination:
                shutil.copyfileobj(payload, destination)
    return source
