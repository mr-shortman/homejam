"""Nodes in the admin area: add, rename and remove them, how they are, their backups and what they load."""

from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from homejam.db import get_db
from homejam.errors import AppError
from homejam.models import BackupRun, Node, NodeSample, User, utcnow
from homejam.node_backup import BackupManager, KeyState, backup_hour, key_state, last_due, set_limit
from homejam.node_music import NodeMusic, Reach
from homejam.nodes import SAMPLE_RETENTION, NodeHub, Report, Storage, has_copy, last_runs, problems, speeds
from homejam.schemas import ApiModel, UtcDateTime
from homejam.security import current_user, new_node_token, require_admin
from homejam.sources import LoadState, Sources

router = APIRouter(prefix="/api/nodes", tags=["nodes"])
MAX_ID = 2**63 - 1
NodeId = Annotated[int, Path(ge=0, le=MAX_ID)]
Admin = Annotated[User, Depends(require_admin)]
Db = Annotated[Session, Depends(get_db)]
SAMPLE_POINTS = 240


class SpeedsOut(BaseModel):
    rtt_ms: float | None
    # From the node to the server, and the other way.
    up_mbit: float | None
    down_mbit: float | None
    disk_ms: float | None
    disk_mb_s: float | None


class RunOut(ApiModel):
    id: int
    status: str
    started_at: UtcDateTime
    finished_at: UtcDateTime | None
    steps: list[dict[str, Any]]
    files: int | None
    total_bytes: int | None
    added_bytes: int | None
    unreadable: bool
    error_code: str | None
    error_text: str | None


class CurrentOut(BaseModel):
    """The backup that runs now."""

    run_id: int
    started_at: UtcDateTime
    phase: str
    # It ends as soon as restic has given its lock back.
    stopping: bool
    files_done: int
    files_total: int
    bytes_done: int
    bytes_total: int
    seconds_left: int | None
    bytes_per_s: int | None
    # What went over the line so far. restic looks through files faster than it can send them.
    moved_bytes: int


class LoadOut(ApiModel):
    """How it helps to load music (`sources.py`)."""

    # `off`: by an admin. `refused`: whoever runs the node does not want it, or it is too old.
    state: LoadState
    # The end of a block by YouTube.
    until: UtcDateTime | None
    songs_today: int
    songs_now: int


class MusicOut(BaseModel):
    """Its copies of songs that can be played (`node_music.py`)."""

    # Which songs whoever runs the node takes; null = it stores none.
    takes: Literal["all", "own"] | None
    storage: Storage | None
    problem: str | None
    # It also has the folder of another server.
    library: bool
    songs: int
    bytes: int
    # What it still gets. While it is being emptied: what still has to come back.
    waiting: int
    waiting_bytes: int
    url: str | None
    # Whether listeners can reach it.
    reach: Reach
    listeners: int


class NodeOut(BaseModel):
    id: int
    name: str
    place: str
    online: bool
    last_seen_at: UtcDateTime | None
    created_at: UtcDateTime
    version: str | None
    storage: Storage | None
    speeds: SpeedsOut
    problems: list[str]
    paused_at: UtcDateTime | None
    limit_mbit: int | None
    queued: bool
    current: CurrentOut | None
    last_run: RunOut | None
    last_backup_at: UtcDateTime | None
    last_check_at: UtcDateTime | None
    last_check_ok: bool | None
    loads_music: bool
    load: LoadOut
    keeps_music: bool
    delivers: bool
    songs_in_backup: bool
    leaving: bool
    # null: it has nothing to do with songs, or is offline.
    music: MusicOut | None


class NodesOut(BaseModel):
    nodes: list[NodeOut]
    # Whether restic is there; only a server without Docker may lack it.
    available: bool
    # `new`: the admin has not stored it yet. `missing`: stored, but the server has lost it.
    key: KeyState
    # The hour of the daily backup, in UTC.
    hour: int
    next_at: UtcDateTime
    # Nodes with a complete backup; how many of them are away from the server, and in how many places.
    copies: int
    away: int
    places: int
    # What the server loads itself.
    load: LoadOut


class NodeCreatedOut(BaseModel):
    id: int
    token: str


class SampleOut(ApiModel):
    at: UtcDateTime
    rtt_ms: float | None
    up_mbit: float | None
    down_mbit: float | None
    disk_ms: float | None
    disk_mb_s: float | None
    free_bytes: int | None


def _text(value: str) -> str:
    return " ".join(value.split())


class NodeIn(BaseModel):
    name: str = Field(max_length=200)
    place: str = Field(default="", max_length=50)
    loads_music: bool = True
    keeps_music: bool = True
    delivers: bool = True

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        if not 1 <= len(_text(value)) <= 50:
            raise ValueError("Node name must be 1-50 characters")
        return _text(value)

    @field_validator("place")
    @classmethod
    def _place(cls, value: str) -> str:
        return _text(value)


class NodePatch(NodeIn):
    name: str = Field(default="-", max_length=200)
    limit_mbit: int | None = Field(default=None, ge=1, le=100_000)
    songs_in_backup: bool = True
    leaving: bool = False


def _hub(request: Request) -> NodeHub:
    hub: NodeHub = request.app.state.nodes
    return hub


def _backups(request: Request) -> BackupManager:
    backups: BackupManager = request.app.state.node_backups
    return backups


def _node(db: Session, node_id: int) -> Node:
    node = db.get(Node, node_id)
    if node is None:
        raise AppError(404, "node_not_found", "Node not found")
    return node


def _current(backups: BackupManager, node_id: int) -> CurrentOut | None:
    current = backups.current
    if current is None or current.node_id != node_id:
        return None
    return CurrentOut(
        run_id=current.run_id,
        started_at=current.started_at,
        phase=current.phase,
        stopping=current.ending is not None,
        files_done=current.files_done,
        files_total=current.files_total,
        bytes_done=current.bytes_done,
        bytes_total=current.bytes_total,
        seconds_left=current.seconds_left,
        bytes_per_s=current.bytes_per_s(),
        moved_bytes=current.moved_bytes(),
    )


def _music(request: Request, db: Session, node: Node, report: Report | None) -> MusicOut | None:
    if report is None or report.music is None:
        return None
    songs: NodeMusic = request.app.state.node_music
    info, music = songs.info(db, node), report.music
    return MusicOut(
        takes=music.takes,
        storage=music.storage,
        problem=music.problem,
        library=music.library,
        songs=info.songs,
        bytes=info.bytes,
        waiting=info.waiting,
        waiting_bytes=info.waiting_bytes,
        url=music.url,
        reach=info.reach,
        listeners=info.listeners,
    )


def overview(request: Request, db: Session) -> NodesOut:
    hub, backups, now = _hub(request), _backups(request), utcnow()
    sources: Sources = request.app.state.sources
    nodes, places, copies, away = [], set(), 0, 0
    for node in db.scalars(select(Node).order_by(Node.id)):
        online, report = hub.online(node.id), hub.report_of(node.id)
        speed = speeds(db, node.id, now)
        last, done = last_runs(db, node.id)
        load = sources.info(node.id)
        if has_copy(node, last, done, report):
            copies += 1
            if node.place:
                away += 1
                places.add(node.place.casefold())
        nodes.append(
            NodeOut(
                id=node.id,
                name=node.name,
                place=node.place,
                online=online,
                last_seen_at=node.last_seen_at,
                created_at=node.created_at,
                version=report.version if report is not None else None,
                storage=report.storage if report is not None else None,
                speeds=SpeedsOut.model_validate(speed, from_attributes=True),
                problems=problems(
                    node,
                    online=online,
                    report=report,
                    slow=speed.slow,
                    last=last,
                    done=done,
                    now=now,
                    loads_nothing=load.state == "failing",
                ),
                paused_at=node.paused_at,
                limit_mbit=node.limit_mbit,
                queued=node.wanted,
                current=_current(backups, node.id),
                last_run=RunOut.model_validate(last) if last is not None else None,
                last_backup_at=done.finished_at if done is not None else None,
                last_check_at=node.last_check_at,
                last_check_ok=node.last_check_ok,
                loads_music=node.loads_music,
                load=LoadOut.model_validate(load),
                keeps_music=node.keeps_music,
                delivers=node.delivers,
                songs_in_backup=node.songs_in_backup,
                leaving=node.leaving,
                music=_music(request, db, node, report),
            )
        )
    return NodesOut(
        nodes=nodes,
        available=backups.available,
        key=key_state(db, request.app.state.settings),
        hour=backup_hour(db),
        next_at=last_due(db, now) + timedelta(days=1),
        copies=copies,
        away=away,
        places=len(places),
        load=LoadOut.model_validate(sources.info(None)),
    )


@router.get("", response_model=NodesOut)
def list_nodes(request: Request, _user: Admin, db: Db) -> NodesOut:
    return overview(request, db)


class SongNodeOut(BaseModel):
    id: int
    name: str
    # It can send songs right now.
    ready: bool


@router.get("/listening", response_model=list[SongNodeOut])
def list_song_nodes(
    request: Request, _user: Annotated[User, Depends(current_user)], db: Db
) -> list[SongNodeOut]:
    """For everybody: the nodes that a device can prefer. Nothing else about them, also not where they are."""
    songs: NodeMusic = request.app.state.node_music
    return [SongNodeOut(id=node.id, name=node.name, ready=ready) for node, ready in songs.choices(db)]


@router.post("", status_code=201, response_model=NodeCreatedOut)
def add_node(body: NodeIn, request: Request, user: Admin, db: Db) -> NodeCreatedOut:
    """The token is shown only here; the database has only its HMAC."""
    token, token_hash = new_node_token(request.app.state.settings)
    node = Node(
        name=body.name,
        place=body.place,
        loads_music=body.loads_music,
        keeps_music=body.keeps_music,
        delivers=body.delivers,
        added_by=user.id,
        token_hash=token_hash,
        created_at=utcnow(),
    )
    db.add(node)
    db.commit()
    _hub(request).publish()
    return NodeCreatedOut(id=node.id, token=token)


@router.patch("/{node_id}", response_model=NodesOut)
def change_node(node_id: NodeId, body: NodePatch, request: Request, _user: Admin, db: Db) -> NodesOut:
    node = _node(db, node_id)
    for name in body.model_fields_set:
        setattr(node, name, getattr(body, name))
    db.commit()
    set_limit(_hub(request), node)
    request.app.state.sources.adopt(node)
    request.app.state.node_music.wake()
    _hub(request).publish()
    # Its name, and whether it sends songs, is something to choose for everybody.
    _hub(request).tell_listeners()
    return overview(request, db)


@router.post("/{node_id}/token", response_model=NodeCreatedOut)
def renew_token(node_id: NodeId, request: Request, _user: Admin, db: Db) -> NodeCreatedOut:
    """For a lost one. The old one stops working at once; the backups on the node stay."""
    node = _node(db, node_id)
    token, node.token_hash = new_node_token(request.app.state.settings)
    db.commit()
    _hub(request).forget(node_id)
    return NodeCreatedOut(id=node_id, token=token)


@router.delete("/{node_id}", status_code=204)
def delete_node(node_id: NodeId, request: Request, _user: Admin, db: Db, lose_songs: bool = False) -> None:
    """What is stored on the node stays there. Without `lose_songs` it is refused while songs are only there:
    then the node has to be emptied first (`leaving`)."""
    node, backups = _node(db, node_id), _backups(request)
    only_here = request.app.state.node_music.only_copies(db, node)
    if only_here and not lose_songs:
        raise AppError(
            409, "node_has_only_copies", "Some songs are only on this node", extra={"songs": only_here}
        )
    backups.stop(db, node, "cancelled")
    backups.let_go(node_id, 10)
    db.delete(node)
    db.commit()
    _hub(request).forget(node_id)
    request.app.state.sources.forget(node_id)
    request.app.state.node_music.forget(node_id)
    _hub(request).publish()
    _hub(request).tell_listeners()


@router.get("/{node_id}/samples", response_model=list[SampleOut])
def node_samples(
    node_id: NodeId, _user: Admin, db: Db, days: Annotated[int, Query(ge=1, le=30)] = 7
) -> list[SampleOut]:
    """How fast it was, the oldest first. For a long time only the worst values of every part of it."""
    _node(db, node_id)
    start = utcnow() - min(timedelta(days=days), SAMPLE_RETENTION)
    rows = db.scalars(
        select(NodeSample)
        .where(NodeSample.node_id == node_id, NodeSample.at >= start)
        .order_by(NodeSample.at)
    ).all()
    width = timedelta(days=days) / SAMPLE_POINTS
    parts: dict[int, list[NodeSample]] = {}
    for row in rows:
        parts.setdefault(int((row.at - start) / width), []).append(row)
    return [_worst(part) for part in parts.values()]


def _worst(rows: list[NodeSample]) -> SampleOut:
    def pick(name: str, choose: Any) -> Any:
        return choose((v for row in rows if (v := getattr(row, name)) is not None), default=None)

    return SampleOut(
        at=rows[0].at,
        rtt_ms=pick("rtt_ms", max),
        up_mbit=pick("up_mbit", min),
        down_mbit=pick("down_mbit", min),
        disk_ms=pick("disk_ms", max),
        disk_mb_s=pick("disk_mb_s", min),
        free_bytes=pick("free_bytes", min),
    )


@router.get("/{node_id}/runs", response_model=list[RunOut])
def node_runs(
    node_id: NodeId, _user: Admin, db: Db, limit: Annotated[int, Query(ge=1, le=200)] = 30
) -> list[BackupRun]:
    """The backups to this node, the newest first."""
    _node(db, node_id)
    return list(
        db.scalars(
            select(BackupRun).where(BackupRun.node_id == node_id).order_by(BackupRun.id.desc()).limit(limit)
        )
    )


@router.post("/{node_id}/backup/{action}", response_model=NodesOut)
def control_backup(
    node_id: NodeId,
    action: Literal["start", "pause", "cancel"],
    request: Request,
    _user: Admin,
    db: Db,
) -> NodesOut:
    """`start` also ends a pause, and goes on where the backup stopped. `pause` holds the backups to this node
    back until then, `cancel` only ends the one that runs or waits: the next one comes at the usual time."""
    node, backups = _node(db, node_id), _backups(request)
    if action == "start":
        backups.start(db, node)
    else:
        backups.stop(db, node, "paused" if action == "pause" else "cancelled")
    _hub(request).publish()
    return overview(request, db)
