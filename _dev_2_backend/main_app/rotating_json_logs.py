"""Disk retention for line-delimited application logs."""

from pathlib import Path


class RotatingJsonLogs:
    def __init__(self, path, max_bytes=8 * 1024 * 1024):
        self.path = Path(path)
        self.previous_path = self.path.with_suffix(".previous.log")
        self.max_bytes = max_bytes

    def append(self, line):
        size = self.path.stat().st_size if self.path.exists() else 0
        if size and size + len(line.encode("utf-8")) > self.max_bytes:
            self.path.replace(self.previous_path)
        with self.path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(line)

    def lines(self):
        for path in (self.previous_path, self.path):
            try:
                stream = path.open("r", encoding="utf-8")
            except FileNotFoundError:
                continue
            with stream:
                yield from stream

    def clear(self):
        self.previous_path.unlink(missing_ok=True)
        self.path.unlink(missing_ok=True)
