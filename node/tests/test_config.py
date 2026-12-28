from pathlib import Path

import pytest

from homejam_node.config import ConfigError, load_config

REQUIRED = {"SERVER_URL": "https://music.example.com/", "NODE_TOKEN": " bd_x "}


def test_defaults() -> None:
    config = load_config({**REQUIRED, "BACKUP_MAX_GB": "", "KEEP_DELETED_DAYS": ""})
    assert (config.server_url, config.token) == ("https://music.example.com", "bd_x")
    assert (config.backup_folder, config.max_bytes, config.keep_deleted_days) == (None, None, 30)


def test_everything() -> None:
    config = load_config(
        {**REQUIRED, "BACKUP_FOLDER": "/backup", "BACKUP_MAX_GB": "2", "KEEP_DELETED_DAYS": "0"}
    )
    assert (config.backup_folder, config.max_bytes, config.keep_deleted_days) == (
        Path("/backup"),
        2 * 1024**3,
        0,
    )


@pytest.mark.parametrize(
    "wrong",
    [
        {"SERVER_URL": ""},
        {"SERVER_URL": "music.example.com"},
        {"NODE_TOKEN": ""},
        {"BACKUP_FOLDER": "relative"},
        {"BACKUP_MAX_GB": "0"},
        {"BACKUP_MAX_GB": "1.5"},
        {"KEEP_DELETED_DAYS": "-1"},
    ],
)
def test_mistakes(wrong: dict[str, str]) -> None:
    with pytest.raises(ConfigError):
        load_config({**REQUIRED, **wrong})
