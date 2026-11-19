"""Shared test fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from aged.cli import aged
from aged.keys import create_key


@pytest.fixture(autouse=True)
def isolated_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep every test away from the real home directory and environment."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.delenv("BASH_COMPLETION_USER_DIR", raising=False)
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("FORCE_COLOR", raising=False)
    monkeypatch.delenv("TERM", raising=False)


@pytest.fixture
def runner() -> CliRunner:
    return CliRunner()


@pytest.fixture
def key(tmp_path: Path) -> Path:
    path = tmp_path / "keys" / "age.key"
    create_key(path)
    return path


@pytest.fixture
def plain(tmp_path: Path) -> Path:
    path = tmp_path / "notes.txt"
    path.write_text("hello\n", encoding="utf-8")
    return path


@pytest.fixture
def encrypted(runner: CliRunner, key: Path, plain: Path) -> Path:
    result = runner.invoke(
        aged,
        ["encrypt", str(plain), "--key", str(key)],
    )
    assert result.exit_code == 0, result.output
    return plain.with_name("notes.txt.age")
