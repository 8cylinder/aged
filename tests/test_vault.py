"""Tests for encrypt, decrypt, diff, and view."""

from __future__ import annotations

import stat
from contextlib import nullcontext
from io import StringIO
from pathlib import Path

import pytest
from click.testing import CliRunner, Result
from rich.console import Console

from aged import vault
from aged.cli import aged
from aged.errors import AgedError
from aged.keys import create_key
from aged.ui import Ui


def _invoke(
    runner: CliRunner,
    args: list[str],
    key: Path,
) -> Result:
    return runner.invoke(aged, [*args, "--key", str(key)])


def test_encrypt_creates_binary_age_file(
    runner: CliRunner, key: Path, plain: Path
) -> None:
    result = _invoke(runner, ["encrypt", str(plain)], key)
    assert result.exit_code == 0, result.stderr
    encrypted = plain.with_name("notes.txt.age")
    assert encrypted.exists()
    assert encrypted.read_bytes() != plain.read_bytes()
    assert stat.S_IMODE(encrypted.stat().st_mode) == 0o600
    assert "encrypted" in _flat(result.stdout)


def test_encrypt_accepts_age_suffix(
    runner: CliRunner, key: Path, plain: Path
) -> None:
    result = _invoke(runner, ["encrypt", str(plain) + ".age"], key)
    assert result.exit_code == 0, result.stderr
    assert plain.with_name("notes.txt.age").exists()


def test_round_trip(
    runner: CliRunner, key: Path, plain: Path, encrypted: Path
) -> None:
    plain.unlink()
    result = _invoke(runner, ["decrypt", str(plain)], key)
    assert result.exit_code == 0, result.stderr
    assert plain.read_text("utf-8") == "hello\n"


def test_decrypt_accepts_age_suffix(
    runner: CliRunner, key: Path, plain: Path, encrypted: Path
) -> None:
    plain.unlink()
    result = _invoke(runner, ["decrypt", str(encrypted)], key)
    assert result.exit_code == 0, result.stderr
    assert plain.read_text("utf-8") == "hello\n"


def test_encrypt_refuses_to_overwrite(
    runner: CliRunner, key: Path, plain: Path
) -> None:
    encrypted = plain.with_name("notes.txt.age")
    encrypted.write_bytes(b"keep me")
    result = _invoke(runner, ["encrypt", str(plain)], key)
    assert result.exit_code == 1
    assert "destination exists" in result.stderr
    assert encrypted.read_bytes() == b"keep me"


def test_encrypt_force_backs_up(
    runner: CliRunner, key: Path, plain: Path
) -> None:
    encrypted = plain.with_name("notes.txt.age")
    encrypted.write_bytes(b"keep me")
    result = _invoke(runner, ["encrypt", str(plain), "--force"], key)
    assert result.exit_code == 0, result.stderr
    assert encrypted.read_bytes() != b"keep me"
    assert plain.with_name("notes.txt.age.bak").read_bytes() == b"keep me"


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_decrypt_force_backs_up(
    runner: CliRunner, key: Path, plain: Path, encrypted: Path
) -> None:
    plain.write_text("local edits\n", encoding="utf-8")
    result = _invoke(runner, ["decrypt", str(plain), "--force"], key)
    assert result.exit_code == 0, result.stderr
    assert plain.read_text("utf-8") == "hello\n"
    assert (
        plain.with_name("notes.txt.bak").read_text("utf-8") == "local edits\n"
    )


def test_encrypt_dry_run_changes_nothing(
    runner: CliRunner, key: Path, plain: Path
) -> None:
    result = _invoke(runner, ["encrypt", str(plain), "-d"], key)
    assert result.exit_code == 0
    assert "would encrypt" in result.stdout
    assert not plain.with_name("notes.txt.age").exists()


def test_decrypt_dry_run_changes_nothing(
    runner: CliRunner, key: Path, plain: Path, encrypted: Path
) -> None:
    plain.unlink()
    result = _invoke(runner, ["decrypt", str(plain), "-d"], key)
    assert result.exit_code == 0
    assert "would decrypt" in result.stdout
    assert not plain.exists()


def test_encrypt_missing_plain_file(
    runner: CliRunner, key: Path, tmp_path: Path
) -> None:
    result = _invoke(runner, ["encrypt", str(tmp_path / "nope.txt")], key)
    assert result.exit_code == 1
    assert "file does not exist" in result.stderr


def test_decrypt_missing_encrypted_file(
    runner: CliRunner, key: Path, plain: Path
) -> None:
    result = _invoke(runner, ["decrypt", str(plain)], key)
    assert result.exit_code == 1
    assert "encrypted file does not exist" in result.stderr


def test_decrypt_with_wrong_key(
    runner: CliRunner, key: Path, plain: Path, encrypted: Path, tmp_path: Path
) -> None:
    other = tmp_path / "other.key"
    create_key(other)
    plain.unlink()
    result = _invoke(runner, ["decrypt", str(plain)], other)
    assert result.exit_code == 1
    assert "cannot decrypt" in result.stderr


def test_decrypt_corrupt_file(
    runner: CliRunner, key: Path, plain: Path
) -> None:
    encrypted = plain.with_name("notes.txt.age")
    encrypted.write_bytes(b"not an age file")
    plain.unlink()
    result = _invoke(runner, ["decrypt", str(plain)], key)
    assert result.exit_code == 1
    assert "cannot decrypt" in _flat(result.stderr)


def test_diff_identical(
    runner: CliRunner, key: Path, plain: Path, encrypted: Path
) -> None:
    result = _invoke(runner, ["diff", str(plain)], key)
    assert result.exit_code == 0
    assert "matches the encrypted copy" in _flat(result.stdout)
    assert result.stderr == ""


def test_diff_shows_changes(
    runner: CliRunner, key: Path, plain: Path, encrypted: Path
) -> None:
    plain.write_text("hello changed\n", encoding="utf-8")
    result = _invoke(runner, ["diff", str(plain)], key)
    assert result.exit_code == 1
    assert "--- " in result.stdout
    assert "+++ " in result.stdout
    assert "-hello changed" in result.stdout
    assert "+hello" in result.stdout
    assert "does not match" in _flat(result.stderr)


def test_diff_non_utf8(
    runner: CliRunner, key: Path, plain: Path, encrypted: Path
) -> None:
    plain.write_bytes(b"\xff\xfe")
    result = _invoke(runner, ["diff", str(plain)], key)
    assert result.exit_code == 1
    assert "not UTF-8 text" in result.stdout


def test_diff_reports_missing_key_argument_paths(
    runner: CliRunner, key: Path, tmp_path: Path
) -> None:
    result = _invoke(runner, ["diff", str(tmp_path / "nope.txt")], key)
    assert result.exit_code == 1
    assert "file does not exist" in result.stderr


def test_view_writes_plain_bytes(
    runner: CliRunner, key: Path, plain: Path, encrypted: Path
) -> None:
    result = _invoke(runner, ["view", str(plain)], key)
    assert result.exit_code == 0
    assert result.stdout_bytes == b"hello\n"


def test_view_replaces_invalid_utf8(
    runner: CliRunner, key: Path, plain: Path, encrypted: Path
) -> None:
    plain.write_bytes(b"\xff\xfe")
    _encrypt(runner, key, plain)
    result = _invoke(runner, ["view", str(plain)], key)
    assert result.exit_code == 0
    assert "\ufffd" in result.stdout


def test_view_uses_pager_on_terminal(
    runner: CliRunner,
    key: Path,
    plain: Path,
    encrypted: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stream = StringIO()
    console = Console(file=stream, force_terminal=True, width=80)
    ui = Ui(out=console, err=Console(file=StringIO()))
    monkeypatch.setattr(Console, "pager", lambda self: nullcontext())
    vault.view(encrypted, key, ui)
    assert "hello" in stream.getvalue()


def test_pair_rejects_bare_suffix(tmp_path: Path) -> None:
    with pytest.raises(AgedError, match="invalid file name"):
        vault.pair(tmp_path / ".age")


def test_encrypt_directory_argument(
    runner: CliRunner, key: Path, tmp_path: Path
) -> None:
    directory = tmp_path / "dir"
    directory.mkdir()
    result = _invoke(runner, ["encrypt", str(directory)], key)
    assert result.exit_code == 1
    assert "not a regular file" in result.stderr


def _encrypt(runner: CliRunner, key: Path, plain: Path) -> None:
    result = _invoke(runner, ["encrypt", str(plain), "--force"], key)
    assert result.exit_code == 0, result.stderr


def _flat(text: str) -> str:
    return " ".join(text.split())
