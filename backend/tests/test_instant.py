"""Search results that are played at once: borrowed, loaded before everything else."""

import asyncio
import threading
import time
from collections.abc import Callable
from datetime import timedelta
from typing import Any, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from homejam import media
from homejam.api import instant
from homejam.config import Settings
from homejam.downloader import DownloadError, DownloadPacer
from homejam.models import ImportJob, ImportJobItem, Track, User, utcnow
from homejam.worker import Worker
from tests.fakes import FakeDownloader, fake_video
from tests.helpers import create_track, db_session
from tests.test_ytmusic_api import vid

SOUNDCLOUD_URL = "https://soundcloud.com/some-artist/some-track"


class Searcher:
    """Bob, who taps on search results. No request waits, so the tests decide when the worker runs."""

    def __init__(self, admin: TestClient, http: TestClient) -> None:
        self.admin = admin
        self.http = http
        self.app = cast(FastAPI, admin.app)
        self.fake = FakeDownloader()
        self.app.state.downloader = self.fake
        self.worker: Worker = self.app.state.worker

    def tap(self, number: int = 1, **values: Any) -> Any:
        self.fake.videos.setdefault(vid(number), fake_video(vid(number)))
        body = {
            "url": f"https://music.youtube.com/watch?v={vid(number)}",
            "title": f"Tune {number}",
            "artists": ["Band", "Guest"],
            "album": "Record",
            "duration_s": 200,
        }
        return self.http.post("/api/instant", json={**body, **values})

    def work(self) -> None:
        asyncio.run(self.worker.run_until_idle())

    def tracks(self) -> list[Track]:
        with db_session(self.admin) as db:
            return list(db.scalars(select(Track).order_by(Track.id)))

    def jobs(self) -> int:
        with db_session(self.admin) as db:
            return len(db.scalars(select(ImportJob)).all())


@pytest.fixture
def bob(
    admin_client: TestClient,
    client_factory: Callable[[str], TestClient],
    monkeypatch: pytest.MonkeyPatch,
) -> Searcher:
    monkeypatch.setattr(instant, "HOLD_S", 0.0)
    return Searcher(admin_client, client_factory("bob"))


def code(response: Any) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_a_song_is_borrowed_and_ready_after_the_download(bob: Searcher) -> None:
    first = bob.tap()
    assert first.status_code == 200
    track = first.json()
    assert (track["title"], track["artist"]["name"], track["status"]) == (
        "Tune 1",
        "Band",
        "pending",
    )
    assert (track["temporary"], track["private"], track["album"]["title"]) == (True, True, "Record")
    assert [guest["name"] for guest in track["guests"]] == ["Guest"]
    # Nobody was asked for what the search already knew.
    assert bob.fake.calls == []

    bob.work()
    assert bob.fake.calls == [("download", vid(1))]
    again = bob.tap().json()
    assert (again["id"], again["status"], again["title"]) == (track["id"], "ready", "Tune 1")
    assert again["gain_db"] is not None
    assert bob.http.get(f"/api/tracks/{track['id']}/stream").status_code == 200
    assert bob.jobs() == 0
    # It is in no list, and nobody else sees it.
    assert bob.http.get("/api/tracks").json()["items"] == []
    assert bob.http.get("/api/import/jobs").json() == []
    assert bob.admin.get(f"/api/tracks/{track['id']}").status_code == 404


def test_one_request_waits_until_the_song_is_there(bob: Searcher, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(instant, "HOLD_S", 30.0)
    hurried = threading.Event()
    hurry = bob.worker.hurry

    def noticed(track_id: int) -> None:
        hurry(track_id)
        hurried.set()

    monkeypatch.setattr(bob.worker, "hurry", noticed)

    def work() -> None:
        assert hurried.wait(10)
        bob.work()

    thread = threading.Thread(target=work)
    thread.start()
    answer = bob.tap()
    thread.join()
    assert (answer.status_code, answer.json()["status"]) == (200, "ready")


def test_a_song_of_the_library_plays_as_it_is(bob: Searcher, settings: Settings) -> None:
    with db_session(bob.admin) as db:
        track_id = create_track(db, settings, vid(1), title="Mine").id
    track = bob.tap().json()
    assert (track["id"], track["title"], track["temporary"]) == (track_id, "Mine", False)
    assert bob.fake.calls == []


def test_the_import_keeps_a_borrowed_song(bob: Searcher) -> None:
    track_id = bob.tap().json()["id"]
    bob.work()
    url = f"https://music.youtube.com/watch?v={vid(1)}"
    assert bob.http.post("/api/import", json={"url": url, "mode": "video"}).status_code == 201
    kept = bob.http.get(f"/api/tracks/{track_id}").json()
    assert (kept["temporary"], kept["private"], kept["status"]) == (False, False, "ready")


def test_it_comes_before_a_long_import_and_in_a_slot_of_its_own(bob: Searcher) -> None:
    bob.app.state.settings.max_parallel_downloads = 0
    with db_session(bob.admin) as db:
        user = db.scalar(select(User.id).where(User.username == "bob"))
        job = ImportJob(user_id=user, url="https://x", type="playlist", title="Long", status="queued")
        job.created_at = utcnow()
        db.add(job)
        db.flush()
        item = ImportJobItem(job_id=job.id, position=0, youtube_id=vid(9), title="Other", status="queued")
        db.add(item)
        db.commit()
    bob.tap()
    bob.work()
    assert bob.fake.calls == [("download", vid(1))]
    assert bob.fake.urgent == [vid(1)]


def test_the_title_of_a_video_is_taken_apart(bob: Searcher) -> None:
    track = bob.tap(
        title="Some Band - Some Song (Official Video)", artists=[], album=None, channel="VEVO"
    ).json()
    assert (track["title"], track["artist"]["name"]) == ("Some Song", "Some Band")
    bob.work()
    # The download knows more.
    assert not bob.tracks()[0].needs_metadata


def test_a_song_of_soundcloud(bob: Searcher) -> None:
    bob.fake.urls[SOUNDCLOUD_URL] = fake_video("123456789")
    assert bob.tap(url=SOUNDCLOUD_URL, artists=[], channel="Someone").json()["status"] == "pending"
    bob.work()
    assert bob.tap(url=SOUNDCLOUD_URL, artists=[], channel="Someone").json()["status"] == "ready"
    assert [call for call in bob.fake.calls if call[0].startswith("download")] == [
        ("download_url", SOUNDCLOUD_URL)
    ]


def test_a_song_that_fails_says_why_and_leaves_nothing(
    bob: Searcher, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(instant, "HOLD_S", 30.0)
    bob.fake.videos[vid(1)] = DownloadError("geo_blocked", "")
    hurry = bob.worker.hurry

    def at_once(track_id: int) -> None:
        hurry(track_id)
        bob.work()

    monkeypatch.setattr(bob.worker, "hurry", at_once)
    assert code(bob.tap()) == (422, "geo_blocked")
    assert bob.tracks() == []
    assert bob.jobs() == 0


def test_a_block_is_told_at_once(bob: Searcher, settings: Settings) -> None:
    bob.worker.brake.pull("bot_detected")
    assert code(bob.tap()) == (503, "bot_detected")
    assert bob.tracks() == []
    # What is here still plays.
    with db_session(bob.admin) as db:
        create_track(db, settings, vid(2))
    assert bob.tap(2).json()["status"] == "ready"


def test_wrong_links(bob: Searcher) -> None:
    assert code(bob.tap(url="https://example.com/x"))[0] == 400
    assert bob.tap(title=" ").status_code == 422
    assert bob.tap(artists=[""]).status_code == 422


def test_urgent_starts_pass_those_that_wait() -> None:
    sleeps: list[float] = []
    pacer = DownloadPacer(10, burst=2, urgent_burst=5, clock=lambda: 0.0, sleep=sleeps.append)
    for _ in range(4):
        pacer.wait()
    assert len(sleeps) == 2
    sleeps.clear()
    pacer.wait(urgent=True)
    assert sleeps == []
    # The pauses are made up for by the others.
    pacer.wait()
    assert sleeps[0] >= 35
    for _ in range(5):
        pacer.wait(urgent=True)
    assert len(sleeps) > 1


def test_the_loudness_is_the_same_as_that_of_the_result(bob: Searcher, settings: Settings) -> None:
    """It is measured on the source, while that is still being converted."""
    bob.tap()
    bob.work()
    track = bob.tracks()[0]
    assert track.file_path is not None
    measured = media.measure_loudness(settings.data_dir / track.file_path)
    assert track.loudness_lufs == pytest.approx(measured, abs=0.3)


def edit(bob: Searcher, track_id: int, **values: Any) -> None:
    with db_session(bob.admin) as db:
        track = db.get_one(Track, track_id)
        for name, value in values.items():
            setattr(track, name, value)
        db.commit()


def test_an_id_that_belongs_to_somebody_else_meanwhile(
    bob: Searcher, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SQLite gives the id of a deleted track to the next one, and that may be private."""
    monkeypatch.setattr(instant, "HOLD_S", 0.5)
    swapped = False
    hurry = bob.worker.hurry

    def swap(track_id: int) -> None:
        nonlocal swapped
        hurry(track_id)
        if swapped:
            return
        swapped = True
        with db_session(bob.admin) as db:
            admin = db.scalar(select(User.id).where(User.role == "admin"))
            db.delete(db.get_one(ImportJob, db.scalar(select(ImportJob.id))))
            track = db.get_one(Track, track_id)
            track.youtube_id, track.title, track.private_to = vid(7), "Secret", admin
            track.status, track.temporary_until = "ready", None
            db.commit()

    monkeypatch.setattr(bob.worker, "hurry", swap)
    answer = bob.tap()
    assert (answer.status_code, answer.json()["title"], answer.json()["status"]) == (200, "Tune 1", "pending")
    with db_session(bob.admin) as db:
        assert db.scalar(select(Track.title).where(Track.youtube_id == vid(7))) == "Secret"


def test_the_clean_up_leaves_what_an_import_has_taken(bob: Searcher) -> None:
    bob.fake.videos[vid(1)] = DownloadError("geo_blocked", "")
    track_id = bob.tap().json()["id"]
    bob.work()
    with db_session(bob.admin) as db:
        user_id = db.scalar(select(User.id).where(User.username == "bob"))
        assert user_id is not None
        hub = bob.app.state.radio
        db.get_one(Track, track_id)  # as the request saw it
        edit(bob, track_id, status="pending", temporary_until=None)
        hub.finished(db, user_id, track_id, vid(1))
        # A job that is not done yet stays as well.
        edit(bob, track_id, status="ready")
        item = db.scalar(select(ImportJobItem))
        assert item is not None
        item.status = "queued"
        db.commit()
        hub.finished(db, user_id, track_id, vid(1))
    assert len(bob.tracks()) == 1
    assert bob.jobs() == 1


def test_a_song_that_is_kept_while_it_loads_tells_the_library(
    bob: Searcher, monkeypatch: pytest.MonkeyPatch
) -> None:
    track_id = bob.tap().json()["id"]
    seen: list[dict[str, Any]] = []
    publish = bob.app.state.events.publish

    def record(event: Any) -> None:
        if event.type == "track":
            seen.append(event.data)
        publish(event)

    monkeypatch.setattr(bob.app.state.events, "publish", record)
    download = bob.fake.download

    def keep(*args: Any, **options: Any) -> Any:
        url = f"https://music.youtube.com/watch?v={vid(1)}"
        assert bob.http.post("/api/import", json={"url": url, "mode": "video"}).status_code == 201
        seen.clear()
        return download(*args, **options)

    monkeypatch.setattr(bob.fake, "download", keep)
    bob.work()
    assert [event for event in seen if (event["id"], event["status"]) == (track_id, "ready")]


def test_who_asks_again_hears_of_the_failure(bob: Searcher) -> None:
    bob.fake.videos[vid(1)] = DownloadError("geo_blocked", "")
    bob.tap()
    bob.work()
    assert code(bob.tap(again=True)) == (422, "geo_blocked")
    assert bob.tracks() == []
    # A new tap tries it again.
    assert bob.tap().json()["status"] == "pending"
    bob.work()
    assert bob.tap().json()["status"] == "pending"


def test_jobs_that_nobody_asked_about_any_more_go(bob: Searcher) -> None:
    track_id = bob.tap().json()["id"]
    bob.tap(2)
    bob.work()
    bob.tap(3)
    edit(bob, track_id, temporary_until=None)
    hub = bob.app.state.radio
    hub.clean_up()
    assert bob.jobs() == 3
    hub.now = lambda: utcnow() + timedelta(hours=2)
    hub.clean_up()
    assert bob.jobs() == 1  # the one that still loads


def test_no_cover_is_left_of_a_song_that_failed(
    bob: Searcher, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_covers = media.make_covers

    def slowly(*args: Any) -> None:
        time.sleep(0.3)
        make_covers(*args)

    def broken(*_args: Any, **_options: Any) -> None:
        raise media.MediaError("broken")

    monkeypatch.setattr(media, "make_covers", slowly)
    monkeypatch.setattr(media, "to_m4a", broken)
    bob.tap()
    bob.work()
    assert code(bob.tap(again=True)) == (422, "processing_failed")
    assert list((settings.data_dir / "covers").glob(f"{vid(1)}*")) == []


def test_many_taps_leave_the_slots_of_the_others_alone(bob: Searcher) -> None:
    for number in range(1, 5):
        bob.tap(number)
    with db_session(bob.admin) as db:
        job = ImportJob(user_id=1, url="https://x", type="playlist", title="Long", status="queued")
        job.created_at = utcnow()
        db.add(job)
        db.flush()
        item = ImportJobItem(job_id=job.id, position=0, youtube_id=vid(9), title="Other", status="queued")
        db.add(item)
        db.commit()
        other = item.id
    assert bob.worker.claim_next(False) == other
    # Without anything else to do they help.
    assert bob.worker.claim_next(False) is not None


def test_what_was_deleted_is_not_urgent_any_more(bob: Searcher) -> None:
    track_id = bob.tap().json()["id"]
    assert bob.worker._urgent == {track_id}
    with db_session(bob.admin) as db:
        db.delete(db.get_one(ImportJob, db.scalar(select(ImportJob.id))))
        db.commit()
    assert bob.worker.claim_next(False, urgent=True) is None
    assert bob.worker._urgent == set()


def test_the_loudness_of_a_file_that_stays(
    bob: Searcher, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Somebody else has the source privately: its file is kept, so the new download says nothing about it."""
    with db_session(bob.admin) as db:
        admin = db.scalar(select(User.id).where(User.role == "admin"))
        track = create_track(db, settings, vid(1))
        track.private_to = admin
        db.commit()
        assert track.file_path is not None
        kept = settings.data_dir / track.file_path
    kept.parent.mkdir(parents=True, exist_ok=True)
    if not kept.is_file():
        kept.write_bytes(b"x")
    measured: list[Any] = []

    def measure(path: Any) -> float:
        measured.append(path)
        return -20.0

    sample = media.AudioInfo("aac", 128, 3, 1, 44100, None, 2)
    probe = media.probe_audio
    monkeypatch.setattr(media, "measure_loudness", measure)
    monkeypatch.setattr(media, "probe_audio", lambda path: probe(path) if path != kept else sample)
    bob.tap()
    bob.work()
    assert measured == [kept]
