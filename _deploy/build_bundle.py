"""Package a source checkout into a single Ubuntu installer without local configuration."""

import argparse
import io
import json
import re
import shlex
import subprocess
import tarfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--language", required=True, choices=("zh", "en"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    deployment = root / "_deploy"
    release_metadata_name = "_dev_2_backend/version_release"
    release_metadata = (root / release_metadata_name).read_bytes()
    versions = re.findall(
        r"^\[([0-9]+\.[0-9]+\.[0-9]+)\][ \t]*\r?$",
        release_metadata.decode("utf-8-sig"),
        re.MULTILINE,
    )
    release_version = next((version for version in versions if version != "0.0.0"), None)
    if release_version is None:
        parser.error("version_release does not contain a release version")
    listed = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--",
        "_dev_2_backend", "_deploy", "LICENSE"],
        cwd=root,
    )
    ignored = subprocess.run(
        ["git", "check-ignore", "--no-index", "-z", "--stdin"],
        cwd=root, input=listed, capture_output=True,
    )
    if ignored.returncode not in {0, 1}:
        raise subprocess.CalledProcessError(ignored.returncode, ignored.args, stderr=ignored.stderr)
    included_names = set(listed.decode("utf-8").split("\0")) - set(ignored.stdout.decode("utf-8").split("\0"))
    installer = (deployment / "install.sh").read_text(encoding="utf-8")
    messages = json.loads((deployment / f"i18n/{args.language}.json").read_text(encoding="utf-8"))["install"]
    declarations = [
        f"readonly installer_language={args.language}",
        f"readonly installer_release_version={release_version}",
        "declare -Ar ui=(",
    ]
    declarations.extend(f"  [{key}]={shlex.quote(value)}" for key, value in messages.items())
    declarations.append(")")
    installer = installer.replace("# __COINCOCK_I18N__", "\n".join(declarations))
    banner = (deployment / "install-banner.txt").read_text(encoding="utf-8")
    if not banner.endswith("\n"):
        banner += "\n"
    installer = installer.replace(
        "# __COINCOCK_BANNER__", f"cat <<'COINCOCK_BANNER'\n{banner}COINCOCK_BANNER"
    )
    with args.output.open("wb") as output:
        output.write(installer.encode("utf-8"))
        output.write(b"\n__COINCOCK_PAYLOAD__\n")
        with tarfile.open(fileobj=output, mode="w|gz") as archive:
            for name in sorted(included_names - {""}):
                if name in {"_dev_2_backend/version", "_deploy/security_migration.py",
                            "_deploy/build_security_migration.py"}:
                    continue
                relative = Path(name)
                if any(part.startswith(".env") or part == "data" for part in relative.parts):
                    continue
                source = root / relative
                if not source.is_file() or source.is_symlink():
                    continue
                # 安装包内的目录与实际安装到 /opt/coincock 的布局一致。
                if name == "LICENSE":
                    target = Path("backend", "LICENSE")
                else:
                    target_root = "backend" if relative.parts[0] == "_dev_2_backend" else "deploy"
                    target = Path(target_root, *relative.parts[1:])
                contents = release_metadata if name == release_metadata_name else source.read_bytes()
                if relative.suffix == ".sh" or relative.name == "coincock":
                    contents = contents.replace(b"\r\n", b"\n")
                if target.as_posix() == "deploy/uninstall.sh":
                    uninstall_messages = ["declare -Ar ui=("]
                    uninstall_messages.extend(
                        f"  [{key}]={shlex.quote(value)}"
                        for key, value in messages.items() if key.startswith("uninstall_")
                    )
                    uninstall_messages.append(")")
                    contents = contents.replace(
                        b"# __COINCOCK_UNINSTALL_I18N__", "\n".join(uninstall_messages).encode("utf-8")
                    )
                info = tarfile.TarInfo(target.as_posix())
                info.size = len(contents)
                info.mode = 0o644
                archive.addfile(info, io.BytesIO(contents))


if __name__ == "__main__":
    main()
