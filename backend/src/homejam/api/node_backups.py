"""What all backups on the nodes have in common: the key and the hour."""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from homejam.api.nodes import Admin, Db, NodesOut, overview
from homejam.models import get_server_state, set_server_state, utcnow
from homejam.node_backup import KEY_SAVED, backup_key, set_backup_hour

router = APIRouter(prefix="/api/node-backups", tags=["nodes"])


class KeyOut(BaseModel):
    key: str
    saved: bool


class SettingsIn(BaseModel):
    # In UTC.
    hour: int = Field(ge=0, le=23)


@router.get("/key", response_model=KeyOut)
def read_key(request: Request, _user: Admin, db: Db) -> KeyOut:
    return KeyOut(
        key=backup_key(request.app.state.settings), saved=get_server_state(db, KEY_SAVED) is not None
    )


@router.post("/key/saved", response_model=NodesOut)
def key_saved(request: Request, _user: Admin, db: Db) -> NodesOut:
    """The admin has a copy somewhere else. Only now the backups begin."""
    set_server_state(db, KEY_SAVED, utcnow().isoformat())
    db.commit()
    request.app.state.nodes.publish()
    return overview(request, db)


@router.patch("", response_model=NodesOut)
def change_settings(body: SettingsIn, request: Request, _user: Admin, db: Db) -> NodesOut:
    set_backup_hour(db, body.hour)
    db.commit()
    request.app.state.nodes.publish()
    return overview(request, db)
