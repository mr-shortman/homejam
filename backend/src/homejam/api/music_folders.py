"""The music folders of the operator (`folders.py`): which are in use, who sees their songs, what is missing.

Only the configuration names folders. A path never comes from a client."""

from typing import Literal

from fastapi import APIRouter, Depends, Path, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from homejam.copies import Copies, expected_bytes, is_ahead
from homejam.db import get_db
from homejam.errors import AppError
from homejam.events import EventBus, publish_changed, track_deleted_event
from homejam.folders import (
    FolderScanner,
    Problem,
    change_visibility,
    counts,
    delete_songs,
    problem_of,
)
from homejam.models import MusicFolder, User, utcnow
from homejam.player import PlayerHub
from homejam.schemas import UserRefOut, UtcDateTime
from homejam.security import begin_admin_write, require_admin

router = APIRouter(prefix="/api/admin/music-folders", tags=["music-folders"])
MAX_ID = 2**63 - 1


class MusicFolderOut(BaseModel):
    # None: configured, but not in use yet.
    id: int | None
    name: str
    private_to: UserRefOut | None
    # "removed": in use, but no longer configured.
    problem: Problem | Literal["removed"] | None
    scanning: bool = False
    last_scan_at: UtcDateTime | None = None
    songs: int = 0
    # Songs whose file is gone. Those with an AAC file still play.
    missing: int = 0
    unreadable: int = 0
    # Whether the backups on the nodes contain its files.
    backup: bool = False


class MusicFolderBackupIn(BaseModel):
    backup: bool


class MusicFolderIn(BaseModel):
    name: str
    private_to: int | None


class MusicFolderPatch(BaseModel):
    private_to: int | None


class CopiesOut(BaseModel):
    # Every lossless song gets its AAC copy in advance, not only when somebody needs it.
    ahead: bool
    # The copies that stay otherwise, and about what all of them need.
    limit_bytes: int
    all_bytes: int


class CopiesIn(BaseModel):
    ahead: bool


def _scanner(request: Request) -> FolderScanner:
    scanner: FolderScanner = request.app.state.folders
    return scanner


def _list(request: Request, db: Session) -> list[MusicFolderOut]:
    scanner = _scanner(request)
    configured = scanner.settings.folders
    folders = db.scalars(select(MusicFolder).order_by(MusicFolder.name)).all()
    result = []
    for folder in folders:
        state = scanner.state(folder.id)
        count = counts(db, scanner.settings, folder)
        user = db.get(User, folder.private_to) if folder.private_to is not None else None
        result.append(
            MusicFolderOut(
                id=folder.id,
                name=folder.name,
                private_to=UserRefOut.model_validate(user) if user is not None else None,
                problem="removed" if folder.name not in configured else state.problem,
                scanning=state.scanning,
                last_scan_at=folder.last_scan_at,
                songs=count.songs,
                missing=count.missing,
                unreadable=count.unreadable,
                backup=folder.backup,
            )
        )
    used = {folder.name for folder in folders}
    result += [
        MusicFolderOut(id=None, name=name, private_to=None, problem=problem_of(scanner.settings, root))
        for name, root in configured.items()
        if name not in used
    ]
    return result


def _folder(db: Session, folder_id: int) -> MusicFolder:
    folder = db.get(MusicFolder, folder_id)
    if folder is None:
        raise AppError(404, "folder_not_found", "Music folder not found")
    return folder


def _owner(db: Session, user_id: int | None) -> User | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if user is None:
        raise AppError(404, "user_not_found", "User not found")
    return user


@router.get("", response_model=list[MusicFolderOut])
def list_folders(
    request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> list[MusicFolderOut]:
    return _list(request, db)


@router.post("", response_model=list[MusicFolderOut], status_code=201)
def add_folder(
    body: MusicFolderIn,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[MusicFolderOut]:
    """Put a configured folder into use: its songs appear in the library as they are read."""
    begin_admin_write(db, admin)
    scanner = _scanner(request)
    root = scanner.settings.folders.get(body.name)
    if root is None:
        raise AppError(404, "folder_not_found", "Music folder not found")
    if db.scalar(select(MusicFolder.id).where(MusicFolder.name == body.name)) is not None:
        raise AppError(409, "folder_in_use", "This folder is in use already")
    if problem_of(scanner.settings, root) is not None:
        raise AppError(409, "folder_not_readable", "The server cannot read this folder")
    owner = _owner(db, body.private_to)
    folder = MusicFolder(
        name=body.name,
        private_to=owner.id if owner is not None else None,
        added_by=admin.id,
        created_at=utcnow(),
    )
    db.add(folder)
    db.commit()
    scanner.wake()
    publish_changed(request, "uploads")
    return _list(request, db)


def _copies_out(request: Request, db: Session) -> CopiesOut:
    copies: Copies = request.app.state.copies
    return CopiesOut(
        ahead=is_ahead(db),
        limit_bytes=round(copies.settings.music_copies_gb * 1024**3),
        all_bytes=expected_bytes(db),
    )


@router.get("/copies", response_model=CopiesOut)
def get_copies(
    request: Request, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> CopiesOut:
    return _copies_out(request, db)


@router.put("/copies", response_model=CopiesOut)
def set_copies(
    body: CopiesIn,
    request: Request,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> CopiesOut:
    begin_admin_write(db, admin)
    request.app.state.copies.set_ahead(db, body.ahead)
    publish_changed(request, "uploads")
    return _copies_out(request, db)


@router.post("/scan", status_code=204)
def scan(request: Request, admin: User = Depends(require_admin)) -> None:
    _scanner(request).wake()


@router.patch("/{folder_id}", response_model=list[MusicFolderOut])
def change_folder(
    body: MusicFolderPatch,
    request: Request,
    folder_id: int = Path(..., ge=0, le=MAX_ID),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[MusicFolderOut]:
    scanner = _scanner(request)
    with scanner.hold():
        folder = _folder(db, folder_id)
        merged, hidden = change_visibility(db, scanner.settings, folder, _owner(db, body.private_to))
    request.app.state.node_music.wake()
    player: PlayerHub = request.app.state.player
    for track_id in merged:
        player.track_deleted(track_id)
    for track_id in hidden:
        player.track_deleted(track_id, keep_user=body.private_to)
    publish_changed(request, "library")
    publish_changed(request, "uploads")
    return _list(request, db)


@router.put("/{folder_id}/backup", response_model=list[MusicFolderOut])
def back_up_folder(
    body: MusicFolderBackupIn,
    request: Request,
    folder_id: int = Path(..., ge=0, le=MAX_ID),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[MusicFolderOut]:
    """From the next backup on. Off: the older backups keep the files as long as they exist."""
    _folder(db, folder_id).backup = body.backup
    db.commit()
    publish_changed(request, "uploads")
    return _list(request, db)


def _delete_songs(request: Request, db: Session, folder: MusicFolder, *, missing: bool) -> None:
    bus: EventBus = request.app.state.events
    player: PlayerHub = request.app.state.player
    for track_id, youtube_id, private_to in delete_songs(
        db, _scanner(request).settings, folder, missing=missing
    ):
        bus.publish(track_deleted_event(track_id, youtube_id, private_to))
        player.track_deleted(track_id)
    publish_changed(request, "library")
    publish_changed(request, "uploads")


@router.delete("/{folder_id}/missing", response_model=list[MusicFolderOut])
def delete_missing(
    request: Request,
    folder_id: int = Path(..., ge=0, le=MAX_ID),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[MusicFolderOut]:
    """Delete the songs whose file is gone from the folder."""
    with _scanner(request).hold():
        _delete_songs(request, db, _folder(db, folder_id), missing=True)
    return _list(request, db)


@router.delete("/{folder_id}", response_model=list[MusicFolderOut])
def remove_folder(
    request: Request,
    folder_id: int = Path(..., ge=0, le=MAX_ID),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> list[MusicFolderOut]:
    """Stop using the folder. Its songs leave the library, its files stay as they are."""
    with _scanner(request).hold():
        folder = _folder(db, folder_id)
        _delete_songs(request, db, folder, missing=False)
        db.delete(folder)
        db.commit()
    return _list(request, db)
