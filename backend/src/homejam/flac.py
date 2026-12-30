"""A FLAC file without its tags and pictures, made while it is sent (`file_view.py`)."""

from io import FileIO
from pathlib import Path

from homejam.file_view import FileView

_STREAMINFO = 0
_SEEKTABLE = 3
_LAST = 0x80


def is_flac(path: Path) -> bool:
    """A file of its own format, not FLAC in another container."""
    try:
        return view(path) is not None
    except OSError:
        return False


def view(path: Path) -> FileView | None:
    """None when it is no FLAC file."""
    file = FileIO(path, "rb")
    try:
        found = _read_head(path, file)
    except BaseException:
        file.close()
        raise
    if found is None:
        file.close()
        return None
    return FileView(path, file, *found)


def _read_head(path: Path, file: FileIO) -> tuple[bytes, int, int] | None:
    """The new beginning, and where the audio of the file begins and ends."""
    length = path.stat().st_size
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
        kind, block = header[0] & ~_LAST, int.from_bytes(header[1:])
        offset += 4 + block
        if offset > length:
            return None
        if kind in (_STREAMINFO, _SEEKTABLE):
            kept.append((kind, file.read(block)))
        else:
            file.seek(offset)
        if header[0] & _LAST:
            break
    if not kept or kept[0][0] != _STREAMINFO:
        return None
    head = b"fLaC"
    for number, (kind, data) in enumerate(kept, 1):
        head += bytes([kind | (_LAST if number == len(kept) else 0)]) + len(data).to_bytes(3) + data
    return head, offset, length
