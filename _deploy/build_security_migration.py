"""Build the single-use server migration tool for the security release."""

from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

TAG = "v0.1.4"
ASSET = "coincock-server-migration-v0.1.4.pyz"
ROOT = Path(__file__).resolve().parents[1]


def build(output, tag):
    if tag != TAG:
        raise ValueError("INVALID_MIGRATION_RELEASE")
    backend = ROOT / "_dev_2_backend/main_app"
    with ZipFile(output / ASSET, "w", compression=ZIP_DEFLATED) as archive:
        archive.write(ROOT / "_deploy/security_migration.py", "__main__.py")
        for name in ("release_signature.py", "release-signing.pub"):
            archive.write(backend / name, name)


if __name__ == "__main__":
    directory, tag = sys.argv[1:]
    build(Path(directory), tag)
