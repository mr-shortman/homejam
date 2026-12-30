"""A media file as listeners get it: without tags and pictures, made while it is sent.

Lyrics, comments and pictures of a file may be private and are never sent. A second copy without them would
double the space, so only the beginning is replaced (`flac.py`, `m4a.py`). The bytes only depend on the audio:
new tags do not change what players have loaded before."""

import hashlib
import os
import weakref
from collections.abc import Iterator
from io import FileIO
from pathlib import Path

_BLOCK = 256 * 1024


class FileView:
    """The bytes `head`, and then those of the file from `begin` up to `end`. It keeps the file open, so
    another name or new tags in between do not matter."""

    def __init__(self, path: Path, file: FileIO, head: bytes, begin: int, end: int) -> None:
        self.path = path
        self.head = head
        self.size = len(head) + end - begin
        self.modified = os.fstat(file.fileno()).st_mtime
        self._begin = begin
        self._file = file
        weakref.finalize(self, file.close)

    @property
    def etag(self) -> str:
        """The head has the lengths of all packets or a checksum of the audio."""
        return f'"{hashlib.sha256(self.head).hexdigest()[:20]}-{self.size}"'

    def read(self, start: int, end: int) -> Iterator[bytes]:
        """The bytes from `start` up to `end`, without it."""
        end = min(end, self.size)
        if start < len(self.head):
            part = self.head[start:end]
            yield part
            start += len(part)
        while start < end:
            offset = start - len(self.head) + self._begin
            data = os.pread(self._file.fileno(), min(_BLOCK, end - start), offset)
            if not data:
                return
            start += len(data)
            yield data

    def sha256(self) -> str:
        digest = hashlib.sha256()
        for data in self.read(0, self.size):
            digest.update(data)
        return digest.hexdigest()

    def write_to(self, target: Path) -> None:
        """On the disk when this returns: it may become the only copy."""
        with target.open("wb") as file:
            for data in self.read(0, self.size):
                file.write(data)
            file.flush()
            os.fsync(file.fileno())
