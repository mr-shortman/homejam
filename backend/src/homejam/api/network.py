"""The line of the server and the space for its music, for the admin area."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from homejam.copies import music_limit, set_music_limit
from homejam.db import get_db
from homejam.models import User
from homejam.security import begin_admin_write, require_admin
from homejam.uplink import Uplink

router = APIRouter(prefix="/api/admin/network", tags=["network"])
Admin = Annotated[User, Depends(require_admin)]
Db = Annotated[Session, Depends(get_db)]


class NetworkOut(BaseModel):
    # What the server can send. null: nobody has said it, so nothing is held back.
    uplink_mbit: float | None
    # Who listens over this line now, and what they need of it.
    listeners: int
    reserved_mbit: float
    # So much music stays on the server when nodes have it as well; null = all of it.
    music_limit_gb: float | None


class NetworkIn(BaseModel):
    uplink_mbit: float | None = Field(default=None, ge=0.5, le=100_000)
    music_limit_gb: float | None = Field(default=None, ge=1, le=1_000_000)


def _out(request: Request, db: Session) -> NetworkOut:
    uplink: Uplink = request.app.state.uplink
    return NetworkOut(
        uplink_mbit=uplink.mbit,
        listeners=uplink.listeners(),
        reserved_mbit=round(uplink.reserved() * 8 / 1_000_000, 1),
        music_limit_gb=music_limit(db),
    )


@router.get("", response_model=NetworkOut)
def get_network(request: Request, _user: Admin, db: Db) -> NetworkOut:
    return _out(request, db)


@router.patch("", response_model=NetworkOut)
def change_network(body: NetworkIn, request: Request, user: Admin, db: Db) -> NetworkOut:
    begin_admin_write(db, user)
    if "music_limit_gb" in body.model_fields_set:
        set_music_limit(db, body.music_limit_gb)
    if "uplink_mbit" in body.model_fields_set:
        request.app.state.uplink.save(db, body.uplink_mbit)
    db.commit()
    request.app.state.copies.wake()
    request.app.state.nodes.publish()
    return _out(request, db)
