"""Configuration from environment variables."""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class ConfigError(Exception):
    """A setting is missing or wrong; the message is meant for the person who runs the node."""


@dataclass(frozen=True)
class Config:
    server_url: str
    token: str
    # Where the backups lie, in the format of restic. None: the node is only watched.
    backup_folder: Path | None = None
    # null = as much as the disk has.
    max_bytes: int | None = None
    keep_deleted_days: int = 30
    # Whether the server may load music through the line of this node. Whoever runs the node decides that.
    load_music: bool = False
    # Of a guest of YouTube, never of an account. Without a folder YouTube sees a new guest every time.
    cookies: Path | None = None
    log_level: str = "INFO"


def _number(env: Mapping[str, str], name: str, default: int | None, least: int) -> int | None:
    value = env.get(name, "").strip()
    if not value:
        return default
    if not value.isdecimal() or len(value) > 9 or int(value) < least:
        raise ConfigError(f"{name} is not a whole number from {least}: {value}")
    return int(value)


def _yes(env: Mapping[str, str], name: str) -> bool:
    value = env.get(name, "").strip().lower()
    if value not in ("", "true", "yes", "1", "false", "no", "0"):
        raise ConfigError(f"{name} has to be true or false: {value}")
    return value in ("true", "yes", "1")


def backup_folder(env: Mapping[str, str] = os.environ) -> Path | None:
    value = env.get("BACKUP_FOLDER", "").strip()
    if value and not value.startswith("/"):
        raise ConfigError("BACKUP_FOLDER has to be an absolute path")
    return Path(value) if value else None


def load_config(env: Mapping[str, str] = os.environ) -> Config:
    server_url = env.get("SERVER_URL", "").strip().rstrip("/")
    if not server_url.startswith(("http://", "https://")):
        raise ConfigError("SERVER_URL is required, for example https://music.example.com")
    token = env.get("NODE_TOKEN", "").strip()
    if not token:
        raise ConfigError("NODE_TOKEN is required; the admin area of Homejam shows it once")
    max_gb = _number(env, "BACKUP_MAX_GB", None, 1)
    keep_days = _number(env, "KEEP_DELETED_DAYS", 30, 0)
    assert keep_days is not None
    folder = backup_folder(env)
    return Config(
        server_url=server_url,
        token=token,
        backup_folder=folder,
        max_bytes=max_gb * 1024**3 if max_gb is not None else None,
        keep_deleted_days=keep_days,
        load_music=_yes(env, "LOAD_MUSIC"),
        cookies=folder / ".cookies.txt" if folder is not None else None,
        log_level=env.get("LOG_LEVEL", "").strip().upper() or "INFO",
    )
