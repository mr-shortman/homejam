"""What all backups on the nodes have in common: the key and the hour."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from homejam.api.nodes import Admin, Db, NodesOut, overview
from homejam.db import begin_write
from homejam.errors import AppError
from homejam.node_backup import (
    clean_key,
    confirm_key,
    forget_key,
    is_saved_key,
    key_state,
    make_key,
    read_key,
    set_backup_hour,
    write_key,
)

router = APIRouter(prefix="/api/node-backups", tags=["nodes"])


class KeyOut(BaseModel):
    key: str


class KeyIn(BaseModel):
    key: str = Field(min_length=1, max_length=200)


class SettingsIn(BaseModel):
    # In UTC.
    hour: int = Field(ge=0, le=23)


@router.get("/key", response_model=KeyOut)
def show_key(request: Request, _user: Admin, db: Db) -> KeyOut:
    """Made at the first call. Never again after the admin has stored it."""
    settings = request.app.state.settings
    begin_write(db)
    state, key = key_state(db, settings), read_key(settings)
    if state == "missing":
        raise AppError(409, "backup_key_missing", "The server has lost the key of the backups")
    if key is None:
        key = make_key()
        write_key(settings, key)
    db.commit()
    return KeyOut(key=key)


@router.post("/key/saved", response_model=NodesOut)
def key_saved(body: KeyIn, request: Request, _user: Admin, db: Db) -> NodesOut:
    """The admin has a copy of this key somewhere else. Only now the backups begin."""
    settings = request.app.state.settings
    begin_write(db)
    if key_state(db, settings) == "missing" or read_key(settings) != body.key:
        raise AppError(409, "backup_key_missing", "This is not the key of this server")
    confirm_key(db, body.key)
    db.commit()
    request.app.state.nodes.publish()
    return overview(request, db)


@router.post("/key/restore", response_model=NodesOut)
def restore_key(body: KeyIn, request: Request, _user: Admin, db: Db) -> NodesOut:
    """The admin brings the stored key back after the server has lost it."""
    key = clean_key(body.key)
    if not is_saved_key(db, key):
        raise AppError(422, "wrong_backup_key", "This is another key than the one that was stored")
    write_key(request.app.state.settings, key)
    request.app.state.nodes.publish()
    return overview(request, db)


@router.post("/key/forget", response_model=NodesOut)
def give_up_key(request: Request, _user: Admin, db: Db) -> NodesOut:
    """Only when the server has lost it, and the admin as well."""
    settings = request.app.state.settings
    begin_write(db)
    if key_state(db, settings) == "missing":
        forget_key(db, settings)
    db.commit()
    request.app.state.nodes.publish()
    return overview(request, db)


@router.patch("", response_model=NodesOut)
def change_settings(body: SettingsIn, request: Request, _user: Admin, db: Db) -> NodesOut:
    set_backup_hour(db, body.hour)
    db.commit()
    request.app.state.nodes.publish()
    return overview(request, db)
