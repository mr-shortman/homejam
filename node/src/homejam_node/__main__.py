"""Entry point: `python -m homejam_node`, and with `undelete` or `fill FOLDER` for work by hand."""

import asyncio
import contextlib
import logging
import os
import signal
import sys
from pathlib import Path

from homejam_node.config import ConfigError, backup_folder, load_config
from homejam_node.delivery import Delivery
from homejam_node.fill import FillError, fill
from homejam_node.link import Link
from homejam_node.loading import Loader
from homejam_node.music import MusicStore
from homejam_node.store import DELETED, Store

# `setup.sh` knows by this that the rest is there.
DAMAGED = 3


def undelete() -> None:
    """After somebody deleted the backups through the server."""
    folder = backup_folder()
    if folder is None or not folder.is_dir():
        sys.exit("BACKUP_FOLDER is not set or not there")
    result = Store(folder).bring_back()
    print(f"{result.files} files are back. Now run: restic -r {folder} repair index")
    if result.damaged:
        print(f"{result.damaged} deleted files are damaged and stay in {folder}/{DELETED}")


def fill_from(folder: str) -> None:
    """Songs from a disk, while the node itself goes on."""
    config = load_config()
    logging.basicConfig(level=config.log_level, format="%(message)s")
    if config.keep_music is None or config.backup_folder is None:
        sys.exit("This node keeps no songs: KEEP_MUSIC is off")
    store = Store(config.backup_folder, config.max_bytes, config.keep_deleted_days)
    music = MusicStore(store, config.music_max_bytes, config.keep_deleted_days, tidies=False)
    try:
        result = fill(
            music,
            Path(folder),
            lambda text: print(text, flush=True),
            only_own=config.keep_music == "own",
        )
    except FillError as error:
        sys.exit(str(error))
    except KeyboardInterrupt:
        sys.exit("Stopped. The same command goes on from here")
    print(f"Done: {result.copied} new, {result.there} were there before")
    if result.left_out:
        print(f"{result.left_out} were left out: this node only keeps songs that somebody uploaded")
    if result.damaged:
        print(f"{result.damaged} are damaged on the disk and were left out")
        sys.exit(DAMAGED)


async def serve() -> None:
    config = load_config()
    logging.basicConfig(level=config.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    store = None
    if config.backup_folder is not None:
        store = Store(config.backup_folder, config.max_bytes, config.keep_deleted_days)
        problem = store.problem()
        if problem is not None:
            logging.getLogger(__name__).error("The backup folder cannot be used: %s", problem)
    loader = Loader(config.cookies) if config.load_music else None
    music = delivery = None
    if config.keep_music is not None or config.library is not None:
        music = MusicStore(
            store if config.keep_music is not None else None,
            config.music_max_bytes,
            config.keep_deleted_days,
            config.library,
        )
        if config.public_url is not None:
            delivery = Delivery(music)
            delivery.start(config.delivery_port)
    running = asyncio.create_task(Link(config, store, loader=loader, music=music, delivery=delivery).run())
    loop = asyncio.get_running_loop()
    for wanted in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(wanted, running.cancel)
    with contextlib.suppress(asyncio.CancelledError):
        await running
    if delivery is not None:
        await asyncio.to_thread(delivery.stop)


def main() -> None:
    os.umask(0o077)
    try:
        if sys.argv[1:] == ["undelete"]:
            undelete()
        elif sys.argv[1:2] == ["fill"] and len(sys.argv) == 3:
            fill_from(sys.argv[2])
        elif sys.argv[1:]:
            sys.exit("Usage: python -m homejam_node [undelete | fill FOLDER]")
        else:
            asyncio.run(serve())
    except ConfigError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
