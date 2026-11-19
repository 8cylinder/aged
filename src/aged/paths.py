"""Filesystem locations used by the app."""

from __future__ import annotations

from pathlib import Path

import platformdirs

APP_NAME = "aged"
KEY_NAME = "age.key"


def config_dir() -> Path:
    """Return the per-user configuration directory for the app."""
    return Path(platformdirs.user_config_dir(APP_NAME))


def key_path() -> Path:
    """Return the default age secret key path."""
    return config_dir() / KEY_NAME


def ensure_private_parent(path: Path) -> None:
    """Create the key file's parent directory with mode 0700 if missing."""
    parent = path.parent
    if parent.exists():
        return
    parent.mkdir(parents=True, exist_ok=True)
    parent.chmod(0o700)
