import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile


class DirectorySyncError(OSError):
    """The replacement is visible, but its persistence could not be confirmed."""


def write_json_atomically(path: Path, value: object) -> None:
    temporary = None
    directory_fd = None
    try:
        if sys.platform.startswith("linux"):
            directory_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        with NamedTemporaryFile(
            dir=path.parent, prefix=f".{path.name}.", suffix=".tmp",
            mode="w", encoding="utf-8", newline="\n", delete=False,
        ) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
        if directory_fd is not None:
            try:
                os.fsync(directory_fd)
            except OSError as exc:
                raise DirectorySyncError(exc.errno, exc.strerror) from exc
    except BaseException as exc:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError as cleanup_error:
                exc.add_note(str(cleanup_error))
        raise
    finally:
        if directory_fd is not None:
            os.close(directory_fd)
