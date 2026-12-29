"""Entry point: `python -m homejam_node`, and `python -m homejam_node undelete`."""

import asyncio
import contextlib
import logging
import os
import signal
import sys

from homejam_node.config import ConfigError, backup_folder, load_config
from homejam_node.delivery import Delivery
from homejam_node.link import Link
from homejam_node.loading import Loader
from homejam_node.music import MusicStore
from homejam_node.store import DELETED, Store


def undelete() -> None:
    """After somebody deleted the backups through the server."""
    folder = backup_folder()
    if folder is None or not folder.is_dir():
        sys.exit("BACKUP_FOLDER is not set or not there")
    result = Store(folder).bring_back()
    print(f"{result.files} files are back. Now run: restic -r {folder} repair index")
    if result.damaged:
        print(f"{result.damaged} deleted files are damaged and stay in {folder}/{DELETED}")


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
        elif sys.argv[1:]:
            sys.exit("Usage: python -m homejam_node [undelete]")
        else:
            asyncio.run(serve())
    except ConfigError as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
