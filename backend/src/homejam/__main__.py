"""`python -m homejam` starts the server (used by the Docker image and for local runs)."""

import os
import sys

import uvicorn

from homejam.config import ConfigError, check_data_dir, check_settings, get_settings
from homejam.db import make_engine
from homejam.library_file import prepare_database
from homejam.logging_setup import setup_logging

SHUTDOWN_TIMEOUT_S = 5


def main() -> None:
    os.umask(0o077)
    try:
        settings = get_settings()
        check_settings(settings)
        setup_logging(settings.log_level)
        check_data_dir(settings)
        engine = make_engine(settings)
        try:
            # The app does it as well. Here what is wrong gets a line of its own instead of a traceback.
            prepare_database(engine, settings)
        finally:
            engine.dispose()
    except ConfigError as exc:
        sys.exit(f"Homejam cannot start. {exc}")
    # Child processes (ffmpeg, Deno, the text encoder) have no use for these.
    for name in ("SESSION_SECRET", "DATABASE_URL"):
        os.environ.pop(name, None)
    uvicorn.run(
        "homejam.main:create_app",
        factory=True,
        host="0.0.0.0",
        port=8000,
        proxy_headers=bool(settings.trusted_proxies),
        forwarded_allow_ips=settings.trusted_proxies,
        ws="none",
        limit_concurrency=256,
        server_header=False,
        log_config=None,
        # Event streams never end by themselves; without a limit a restart would wait for every open page.
        timeout_graceful_shutdown=SHUTDOWN_TIMEOUT_S,
    )


if __name__ == "__main__":
    main()
