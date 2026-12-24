"""Build the complete server configuration package and its release manifest."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile


BACKEND_NAME = "coincock-backend-ubuntu.tar.gz"
SERVER_NAME = "coincock-server-ubuntu.tar.gz"
MANIFEST_NAME = "coincock-server-manifest.json"
METADATA_NAME = "coincock-version-release.txt"
VERSION_FILE = "version_backend (Only For Release)"


def digest(path):
    checksum = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(256 * 1024):
            checksum.update(chunk)
    return {"sha256": checksum.hexdigest(), "size": path.stat().st_size}


def build(root, output, tag):
    version = (root / "_dev_2_backend" / VERSION_FILE).read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]{4}", version) or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("INVALID_SERVER_RELEASE")
    files = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "_deploy"], cwd=root,
    ).decode("utf-8").split("\0")
    migration_tools = {"_deploy/security_migration.py", "_deploy/build_security_migration.py"}
    paths = {name: name.removeprefix("_deploy/") for name in files if name and name not in migration_tools}
    paths["_dev_2_backend/main_app/two_step_reset.py"] = "two_step_reset.py"
    paths["_dev_2_backend/main_app/apple_web_release.py"] = "apple_web_release.py"
    paths["_dev_2_backend/main_app/release_signature.py"] = "release_signature.py"
    paths["_dev_2_backend/main_app/release-signing.pub"] = "release-signing.pub"
    paths["_dev_2_backend/strategies/alert_modules/webhook_constants.py"] = "webhook_constants.py"
    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", "-z", "--stdin"], cwd=root,
        input=("\0".join(paths) + "\0").encode("utf-8"), capture_output=True,
    )
    if ignored.returncode != 1:
        raise ValueError("SERVER_PACKAGE_CONTAINS_IGNORED_FILES")
    with tarfile.open(output / SERVER_NAME, "w:gz") as archive:
        for relative, target in sorted(paths.items()):
            source = root / relative
            if not source.is_file() or source.is_symlink():
                raise ValueError("INVALID_SERVER_PACKAGE_FILE")
            contents = source.read_bytes()
            if target.endswith(".sh") or target == "coincock":
                contents = contents.replace(b"\r\n", b"\n")
            if target == "uninstall.sh":
                for language in ("zh", "en"):
                    add_file(archive, f"uninstall-{language}.sh", render_uninstall(root, contents, language))
            add_file(archive, target, contents)
    manifest = {
        "schema": 1, "tag": tag, "backend_version": version,
        "assets": {name: digest(output / name) for name in (BACKEND_NAME, SERVER_NAME, METADATA_NAME)},
    }
    (output / MANIFEST_NAME).write_text(json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8")


def add_file(archive, name, contents):
    info = tarfile.TarInfo(name)
    info.size = len(contents)
    info.mode = 0o644
    archive.addfile(info, io.BytesIO(contents))


def render_uninstall(root, contents, language):
    import shlex

    catalog = json.loads((root / "_deploy" / "i18n" / f"{language}.json").read_text(encoding="utf-8"))["install"]
    declarations = ["declare -Ar ui=("]
    declarations.extend(f"  [{key}]={shlex.quote(value)}" for key, value in catalog.items() if key.startswith("uninstall_"))
    declarations.append(")")
    return contents.replace(b"# __COINCOCK_UNINSTALL_I18N__", "\n".join(declarations).encode("utf-8"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("tag")
    args = parser.parse_args()
    build(Path(__file__).resolve().parent.parent, args.output, args.tag)
