"""A FLAC file without its tags and pictures, made while it is sent.

Lyrics, comments and pictures of a file may be private and are never sent. For files in a music folder a
second copy without them would double the space, so only the blocks at the beginning are replaced."""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

_BLOCK = 256 * 1024
_STREAMINFO = 0
_SEEKTABLE = 3
_LAST = 0x80


@dataclass(frozen=True)
class FlacView:
    path: Path
    # What comes instead of the first `skipped` bytes of the file.
    head: bytes
    skipped: int
    size: int
    modified: float

    def read(self, start: int, end: int) -> Iterator[bytes]:
        """The bytes from `start` up to `end`, without it."""
        if start < len(self.head):
            part = self.head[start:end]
            yield part
            start += len(part)
        if start >= end:
            return
        with self.path.open("rb") as file:
            file.seek(start - len(self.head) + self.skipped)
            left = end - start
            while left > 0:
                data = file.read(min(_BLOCK, left))
                if not data:
                    return
                left -= len(data)
                yield data


def is_flac(path: Path) -> bool:
    """A file of its own format, not FLAC in another container."""
    try:
        return view(path) is not None
    except OSError:
        return False


def view(path: Path) -> FlacView | None:
    """None when it is no FLAC file."""
    with path.open("rb") as file:
        stat = path.stat()
        begin = file.read(10)
        offset = 0
        if begin.startswith(b"ID3") and len(begin) == 10:
            # Some programs put these tags in front. The length has 7 bits per byte.
            size = begin[6] << 21 | begin[7] << 14 | begin[8] << 7 | begin[9]
            offset = 10 + size
        file.seek(offset)
        if file.read(4) != b"fLaC":
            return None
        offset += 4
        kept: list[tuple[int, bytes]] = []
        while True:
            header = file.read(4)
            if len(header) < 4:
                return None
            kind, length = header[0] & ~_LAST, int.from_bytes(header[1:])
            offset += 4 + length
            if offset > stat.st_size:
                return None
            if kind in (_STREAMINFO, _SEEKTABLE):
                kept.append((kind, file.read(length)))
            else:
                file.seek(offset)
            if header[0] & _LAST:
                break
    if not kept or kept[0][0] != _STREAMINFO:
        return None
    head = b"fLaC"
    for number, (kind, data) in enumerate(kept, 1):
        head += bytes([kind | (_LAST if number == len(kept) else 0)]) + len(data).to_bytes(3) + data
    return FlacView(path, head, offset, stat.st_size - offset + len(head), stat.st_mtime)
