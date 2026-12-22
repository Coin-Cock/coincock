"""Version and activate the iPhone and iPad files served by the VPS."""

from contextlib import contextmanager
import os
from pathlib import Path
import re
import shutil
import tarfile
from tempfile import TemporaryDirectory


ROOT = Path("/var/lib/coincock/apple-web-content")
ASSET = "coincock-frontend-apple-web.tar.gz"
VERSION_FILE = "frontend-version.txt"
MAX_PACKAGE_SIZE = 256 * 1024 * 1024
MAX_UNPACKED_SIZE = 512 * 1024 * 1024
TAG_PATTERN = re.compile(r"v[0-9]+\.[0-9]+\.[0-9]+")


@contextmanager
def lock():
    import fcntl

    descriptor = os.open(ROOT, os.O_RDONLY)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


def active_tag():
    try:
        tag = os.readlink(ROOT / "current")
    except FileNotFoundError:
        return None
    if not TAG_PATTERN.fullmatch(tag):
        raise ValueError("INVALID_RELEASE_TAG")
    return tag


def read_version(directory):
    version = (directory / VERSION_FILE).read_text(encoding="utf-8-sig").strip()
    if not re.fullmatch(r"[0-9]{4}", version):
        raise ValueError("INVALID_COMPONENT_VERSION")
    return int(version)


def installed_version():
    tag = active_tag()
    return read_version(ROOT / tag) if tag else None


def unpack(package, target):
    target.mkdir()
    with tarfile.open(package, "r:gz") as archive:
        members = archive.getmembers()
        if sum(member.size for member in members) > MAX_UNPACKED_SIZE:
            raise ValueError("RELEASE_ARCHIVE_TOO_LARGE")
        if any(not (member.isfile() or member.isdir()) for member in members):
            raise ValueError("INVALID_RELEASE_ARCHIVE")
        archive.extractall(target, members=members, filter="data")
    if not all((target / name).is_file() for name in (
        "index.html", "app.webmanifest", "alert-notification-worker.js", VERSION_FILE,
    )):
        raise ValueError("INVALID_RELEASE_ARCHIVE")
    target.chmod(0o755)
    for path in target.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)


def publish(tag, directory):
    release = ROOT / tag
    if not release.exists():
        with TemporaryDirectory(dir=ROOT) as work:
            staged = Path(work) / "content"
            shutil.copytree(directory, staged)
            staged.rename(release)
    if read_version(release) != read_version(directory):
        raise ValueError("FRONTEND_VERSION_MISMATCH")
    switch(tag)


def prune_releases(previous):
    if previous is None:
        return
    active = active_tag()
    if previous == active:
        return
    for release in ROOT.iterdir():
        if (release.name not in {active, previous} and TAG_PATTERN.fullmatch(release.name)
                and not release.is_symlink() and release.is_dir()):
            shutil.rmtree(release)


def discard_release(tag):
    if not TAG_PATTERN.fullmatch(tag) or tag == active_tag():
        return
    directory = ROOT / tag
    if directory.is_dir() and not directory.is_symlink():
        shutil.rmtree(directory)


def switch(tag):
    with TemporaryDirectory(dir=ROOT) as work:
        link = Path(work) / "current"
        link.symlink_to(tag, target_is_directory=True)
        link.replace(ROOT / "current")
