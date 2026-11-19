"""Tests for key creation and loading."""

from __future__ import annotations

import stat
from pathlib import Path

import pytest
from click.testing import CliRunner

from aged.cli import aged
from aged.errors import AgedError
from aged.keys import create_key, load_identity, public_key, read_key_public
from aged.paths import key_path


def _mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_keygen_default_location(runner: CliRunner) -> None:
    result = runner.invoke(aged, ["keygen"])
    assert result.exit_code == 0
    path = key_path()
    assert path.exists()
    assert str(path) in result.stdout.replace("\n", "")
    public = read_key_public(path)
    assert public in result.stdout
    assert public.startswith("age1")
    assert _mode(path) == 0o600
    assert _mode(path.parent) == 0o700


def test_keygen_file_format() -> None:
    path = key_path()
    public = create_key(path)
    lines = path.read_text("utf-8").splitlines()
    assert lines[0].startswith("# created: ")
    assert lines[0].endswith("Z")
    assert lines[1] == f"# public key: {public}"
    assert lines[2].startswith("AGE-SECRET-KEY-1")
    assert len(lines) == 3


def test_keygen_refuses_to_overwrite(runner: CliRunner) -> None:
    assert runner.invoke(aged, ["keygen"]).exit_code == 0
    original = key_path().read_text("utf-8")
    result = runner.invoke(aged, ["keygen"])
    assert result.exit_code == 1
    assert "already exists" in result.stderr
    assert key_path().read_text("utf-8") == original


def test_keygen_custom_path(runner: CliRunner, tmp_path: Path) -> None:
    target = tmp_path / "other" / "my.key"
    result = runner.invoke(aged, ["keygen", "--key", str(target)])
    assert result.exit_code == 0
    assert target.exists()
    assert _mode(target) == 0o600
    assert str(target) in result.stdout.replace("\n", "")


def test_keygen_short_option(runner: CliRunner, tmp_path: Path) -> None:
    target = tmp_path / "short.key"
    result = runner.invoke(aged, ["keygen", "-k", str(target)])
    assert result.exit_code == 0
    assert target.exists()


def test_create_key_twice_raises(tmp_path: Path) -> None:
    path = tmp_path / "age.key"
    create_key(path)
    with pytest.raises(AgedError, match="already exists"):
        create_key(path)


def test_public_key_is_derived(tmp_path: Path) -> None:
    path = tmp_path / "age.key"
    public = create_key(path)
    assert public_key(load_identity(path)) == public
    assert str(load_identity(path)) in path.read_text("utf-8")


def test_load_missing_key(tmp_path: Path) -> None:
    with pytest.raises(AgedError, match="does not exist"):
        load_identity(tmp_path / "nope.key")


def test_load_key_from_directory(tmp_path: Path) -> None:
    directory = tmp_path / "dir.key"
    directory.mkdir()
    with pytest.raises(AgedError, match="not a regular file"):
        load_identity(directory)


def test_load_key_without_secret(tmp_path: Path) -> None:
    path = tmp_path / "age.key"
    path.write_text("# public key: age1abc\n", encoding="utf-8")
    with pytest.raises(AgedError, match="no AGE-SECRET-KEY-1"):
        load_identity(path)


def test_load_key_with_invalid_secret(tmp_path: Path) -> None:
    path = tmp_path / "age.key"
    path.write_text("AGE-SECRET-KEY-1NOTREAL\n", encoding="utf-8")
    with pytest.raises(AgedError, match="invalid key"):
        load_identity(path)


def test_load_key_with_bad_encoding(tmp_path: Path) -> None:
    path = tmp_path / "age.key"
    path.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(AgedError, match="not valid UTF-8"):
        load_identity(path)


def test_encrypt_reports_missing_key(
    runner: CliRunner, plain: Path, tmp_path: Path
) -> None:
    result = runner.invoke(
        aged,
        [
            "encrypt",
            str(plain),
            "--key",
            str(tmp_path / "missing.key"),
        ],
    )
    assert result.exit_code == 1
    assert "key file does not exist" in result.stderr
