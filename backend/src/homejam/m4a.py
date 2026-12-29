"""AAC songs in MP4 files, with their tags on the disk and without them for listeners.

A download is one file with the title, the artists and the cover, so that other programs know what it is.
`view` leaves all of that out again. For the files that `media.to_m4a` makes the result is what they were
before `write_tagged`, byte for byte: players may have loaded a part of them, and nodes keep them.

Only simple files have a view: one audio track, everything in the file itself. For anything else ffmpeg makes
a copy, as for other formats."""

import os
import struct
import sys
from array import array
from collections.abc import Iterator
from io import FileIO
from pathlib import Path

from homejam.file_view import FileView

# Of songs of ten hours; the covers in it are small.
_MAX_MOOV = 64 * 1024**2
_EMPTY_FREE = struct.pack(">I4s", 8, b"free")
# The program that made the file. Not private, and ffmpeg always writes it.
_ENCODER = b"\xa9too"
_KEPT_IN_MOOV = (b"mvhd", b"iods", b"trak")
_KEPT_IN_TRACK = (b"tkhd", b"edts", b"mdia")
# MPEG-4 and MPEG-2 AAC. The same box can also hold MP3.
_AAC = (0x40, 0x66, 0x67, 0x68)
_HANDLER = b"\0\0\0\0\0\0\0\0mdirappl" + b"\0" * 9


_ID_MEAN = struct.pack(">I4sI", 23, b"mean", 0) + b"app.homejam"
_ID_NAME = struct.pack(">I4sI", 14, b"name", 0) + b"id"


class _UnfitError(Exception):
    """Not one of the simple files."""


def _box(kind: bytes, *parts: bytes) -> bytes:
    data = b"".join(parts)
    return struct.pack(">I4s", len(data) + 8, kind) + data


def _boxes(data: bytes, start: int = 0) -> Iterator[tuple[bytes, bytes]]:
    """Kind and whole box, one after the other."""
    while start < len(data):
        if start + 8 > len(data):
            # Some programs end a list with four zeros.
            if any(data[start:]):
                raise _UnfitError
            return
        size, kind = struct.unpack_from(">I4s", data, start)
        if size < 8 or start + size > len(data):
            raise _UnfitError
        yield kind, data[start : start + size]
        start += size


def _child(box: bytes, *kinds: bytes) -> bytes:
    for wanted in kinds:
        found = [inner for kind, inner in _boxes(box, 8) if kind == wanted]
        if len(found) != 1:
            raise _UnfitError
        box = found[0]
    return box


def _check_track(trak: bytes) -> None:
    mdia = _child(trak, b"mdia")
    if _child(mdia, b"hdlr")[16:20] != b"soun":
        raise _UnfitError
    minf = _child(mdia, b"minf")
    references = _child(minf, b"dinf", b"dref")
    if references[12:16] != b"\0\0\0\1" or references[27:28] != b"\1":
        # The audio is in another file.
        raise _UnfitError
    entries = _child(minf, b"stbl", b"stsd")
    if entries[12:16] != b"\0\0\0\1" or entries[20:24] != b"mp4a":
        raise _UnfitError
    place = entries.find(b"esds")
    if place < 0:
        raise _UnfitError
    place += 8
    # An ES descriptor, and in it one of the decoder that begins with the kind of the audio.
    place = _descriptor(entries, place, 0x03)
    flags = entries[place + 2]
    place += 3 + (2 if flags & 0x80 else 0)
    if flags & 0x60:
        raise _UnfitError
    if entries[_descriptor(entries, place, 0x04)] not in _AAC:
        raise _UnfitError


def _descriptor(data: bytes, place: int, tag: int) -> int:
    """Where the content begins, after the tag and a length of up to four bytes."""
    if data[place] != tag:
        raise _UnfitError
    for last in range(place + 1, place + 5):
        if not data[last] & 0x80:
            return last + 1
    raise _UnfitError


def _moved(box: bytes, by: int) -> bytes:
    """The box with other places of the audio in the file."""
    kind = box[4:8]
    if kind in (b"trak", b"mdia", b"minf", b"stbl"):
        return _box(kind, *(_moved(inner, by) for _, inner in _boxes(box, 8)))
    if kind not in (b"stco", b"co64"):
        return box
    places = array("I" if kind == b"stco" else "Q", box[16:])
    if sys.byteorder == "little":
        places.byteswap()
    try:
        places = array(places.typecode, [place + by for place in places])
    except OverflowError as exc:
        raise _UnfitError from exc
    if sys.byteorder == "little":
        places.byteswap()
    return box[:16] + places.tobytes()


def _tag_items(udta: bytes | None) -> tuple[bytes, dict[bytes, bytes]]:
    """The handler and the tags by their kind."""
    handler = _box(b"hdlr", _HANDLER)
    metas = [box for kind, box in _boxes(udta or b"", 8) if kind == b"meta"]
    if len(metas) != 1:
        return handler, {}
    inner = dict(_boxes(metas[0], 12))
    return inner.get(b"hdlr", handler), dict(_boxes(inner.get(b"ilst", b""), 8))


def _tags(handler: bytes, items: bytes) -> bytes:
    return _box(b"udta", _box(b"meta", b"\0\0\0\0", handler, _box(b"ilst", items))) if items else b""


def _open(path: Path) -> FileIO:
    return FileIO(path, "rb")


class _Song:
    """What `view` and `write_tagged` have in common."""

    def __init__(self, file: FileIO) -> None:
        length = os.fstat(file.fileno()).st_size
        place, moov, self.ftyp, free = 0, None, b"", b""
        self.audio: tuple[int, int] | None = None
        while place < length:
            begin = os.pread(file.fileno(), 16, place)
            if len(begin) < 8:
                raise _UnfitError
            size, kind = struct.unpack_from(">I4s", begin)
            if size == 1 and len(begin) == 16:
                (size,) = struct.unpack_from(">Q", begin, 8)
            elif size == 0 and kind == b"mdat":
                size = length - place
            if size < 8 or place + size > length:
                raise _UnfitError
            if kind == b"mdat":
                if self.audio is not None:
                    raise _UnfitError
                self.audio = place, place + size
            elif kind in (b"ftyp", b"moov"):
                if size > _MAX_MOOV or (moov if kind == b"moov" else self.ftyp):
                    raise _UnfitError
                data = os.pread(file.fileno(), size, place)
                if kind == b"moov":
                    moov = data
                else:
                    self.ftyp = data
            elif kind == b"free" and size == 8 and self.audio is None:
                free = _EMPTY_FREE
            elif kind not in (b"free", b"skip", b"wide", b"uuid", b"meta", b"udta"):
                raise _UnfitError
            place += size
        if moov is None or self.audio is None or not self.ftyp:
            raise _UnfitError
        self.free = free
        inner = list(_boxes(moov, 8))
        kinds = [kind for kind, _ in inner]
        if kinds.count(b"trak") != 1 or b"mvex" in kinds or b"mvhd" not in kinds:
            raise _UnfitError
        self.parts = []
        for kind, box in inner:
            if kind == b"trak":
                _check_track(box)
                track = [part for part in _boxes(box, 8) if part[0] in _KEPT_IN_TRACK]
                self.has_edits = any(kind == b"edts" for kind, _ in track)
                box = _box(b"trak", *(part for _, part in track))
            if kind in _KEPT_IN_MOOV:
                self.parts.append(box)
        self.udta = dict(inner).get(b"udta")
        self.handler, items = _tag_items(self.udta)
        self.encoder = items.get(_ENCODER, b"")
        if b"iTunSMPB" in (self.udta or b"") and not self.has_edits:
            # How much silence the encoder added, which would be heard between two songs. ffmpeg knows it from
            # the tags.
            raise _UnfitError

    def head(self, items: bytes = b"") -> bytes:
        """Everything before the audio, with these tags after the name of the encoder."""
        tags = _tags(self.handler, self.encoder + items)
        size = len(self.ftyp) + 8 + sum(map(len, self.parts)) + len(tags) + len(self.free)
        assert self.audio is not None
        by = size - self.audio[0]
        return self.ftyp + _box(b"moov", *(_moved(part, by) for part in self.parts), tags) + self.free


def view(path: Path) -> FileView | None:
    """The song without its tags, None when it is no file that has a view."""
    file = _open(path)
    try:
        song = _Song(file)
        assert song.audio is not None
        return FileView(path, file, song.head(), *song.audio)
    except (_UnfitError, IndexError, struct.error):
        file.close()
        return None
    except BaseException:
        file.close()
        raise


def _item(name: bytes, kind: int, data: bytes) -> bytes:
    return _box(name, _box(b"data", struct.pack(">II", kind, 0), data))


_NAMES = {
    "title": b"\xa9nam",
    "artist": b"\xa9ART",
    "album": b"\xa9alb",
    "album_artist": b"aART",
    "date": b"\xa9day",
}


def _named_item(value: str) -> bytes:
    """The id of the song, where other programs do not show it."""
    data = _box(b"data", struct.pack(">II", 1, 0), value.encode())
    return _box(b"----", _ID_MEAN, _ID_NAME, data)


def id_of(path: Path) -> str | None:
    """The `audio_id` that `write_tagged` left in the file."""
    with _open(path) as file:
        try:
            _, items = _tag_items(_Song(file).udta)
            if items.get(b"----", b"")[8:].startswith(_ID_MEAN + _ID_NAME):
                return items[b"----"][8 + len(_ID_MEAN + _ID_NAME) + 16 :].decode()
        except (_UnfitError, IndexError, struct.error, UnicodeDecodeError):
            pass
    return None


def write_tagged(
    source: Path, target: Path, tags: dict[str, str], cover: Path | None, audio_id: str | None = None
) -> bool:
    """Write the song to `target` with these tags and this JPEG instead of its own. False when the file has no
    view. Checked at the end: `target` has the same view as `source`, so it can replace it."""
    with _open(source) as file:
        try:
            song = _Song(file)
        except (_UnfitError, IndexError, struct.error):
            return False
        items = [_item(name, 1, tags[key].encode()) for key, name in _NAMES.items() if key in tags]
        if "track" in tags:
            items.append(_item(b"trkn", 0, struct.pack(">HHHH", 0, int(tags["track"]), 0, 0)))
        if "disc" in tags:
            items.append(_item(b"disk", 0, struct.pack(">HHH", 0, int(tags["disc"]), 0)))
        if audio_id is not None:
            items.append(_named_item(audio_id))
        if cover is not None:
            items.append(_item(b"covr", 13, cover.read_bytes()))
        assert song.audio is not None
        whole = FileView(source, FileIO(os.dup(file.fileno())), song.head(b"".join(items)), *song.audio)
    whole.write_to(target)
    before, after = view(source), view(target)
    return before is not None and after is not None and before.sha256() == after.sha256()
