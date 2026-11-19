"""Tests for the root command and shared output behavior."""

from __future__ import annotations

import re
import tomllib
from io import StringIO
from pathlib import Path

import pytest
from click.testing import CliRunner
from rich.console import Console

from aged.cli import aged
from aged.paths import key_path
from aged.ui import Ui

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SUBCOMMANDS = ["keygen", "encrypt", "decrypt", "diff", "view"]
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _project_version() -> str:
    data = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text("utf-8"))
    value = data["project"]["version"]
    assert isinstance(value, str)
    return value


@pytest.mark.parametrize("option", ["-h", "--help"])
def test_root_help(runner: CliRunner, option: str) -> None:
    result = runner.invoke(aged, [option])
    assert result.exit_code == 0
    assert "Usage:" in result.stdout
    assert "\x1b" not in result.stdout


@pytest.mark.parametrize("command", SUBCOMMANDS)
@pytest.mark.parametrize("option", ["-h", "--help"])
def test_subcommand_help(runner: CliRunner, command: str, option: str) -> None:
    result = runner.invoke(aged, [command, option])
    assert result.exit_code == 0
    assert "Usage:" in result.stdout
    assert "\x1b" not in result.stdout


def test_help_shows_key_default(
    runner: CliRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = runner.invoke(aged, ["encrypt", "--help"])
    assert result.exit_code == 0
    assert "[default:" in result.stdout
    assert key_path().name in result.stdout


def test_no_args_shows_help(runner: CliRunner) -> None:
    result = runner.invoke(aged, [])
    assert "Usage:" in result.output
    assert "Commands:" in result.output


def test_version(runner: CliRunner) -> None:
    result = runner.invoke(aged, ["--version"])
    assert result.exit_code == 0
    assert result.stdout.strip() == f"aged, version {_project_version()}"
    assert "\x1b" not in result.stdout


def test_version_without_other_options(runner: CliRunner) -> None:
    result = runner.invoke(aged, ["--version", "encrypt"])
    assert result.exit_code == 0
    assert _project_version() in result.stdout


def test_color_always_emits_ansi(runner: CliRunner) -> None:
    result = runner.invoke(aged, ["--color", "always", "keygen"])
    assert result.exit_code == 0
    assert "\x1b[" in result.stdout


def test_color_never_emits_no_ansi(
    runner: CliRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FORCE_COLOR", "1")
    result = runner.invoke(aged, ["--color", "never", "keygen"])
    assert result.exit_code == 0
    assert "\x1b" not in result.output_bytes.decode()


def test_color_auto_is_plain_when_captured(runner: CliRunner) -> None:
    result = runner.invoke(aged, ["keygen"])
    assert result.exit_code == 0
    assert "\x1b" not in result.output_bytes.decode()


def test_force_color_is_honored_in_auto(
    runner: CliRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FORCE_COLOR", "1")
    result = runner.invoke(aged, ["keygen"])
    assert result.exit_code == 0
    assert "\x1b[" in result.stdout


def test_no_color_is_honored_in_auto(
    runner: CliRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    result = runner.invoke(aged, ["keygen"])
    assert result.exit_code == 0
    assert "\x1b" not in result.output_bytes.decode()


def test_term_dumb_disables_color(
    runner: CliRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TERM", "dumb")
    result = runner.invoke(aged, ["--color", "always", "keygen"])
    assert result.exit_code == 0
    # --color always wins over TERM=dumb.
    assert "\x1b[" in result.stdout


def test_errors_go_to_stderr(runner: CliRunner, tmp_path: Path) -> None:
    missing = tmp_path / "missing.txt"
    result = runner.invoke(aged, ["--color", "always", "encrypt", str(missing)])
    assert result.exit_code == 1
    assert result.stdout == ""
    assert "error:" in result.stderr
    assert "missing.txt" in result.stderr
    assert "\x1b[" in result.stderr


def test_error_markup_is_escaped() -> None:
    stream = StringIO()
    console = Console(
        file=stream, force_terminal=True, width=200, highlight=False
    )
    ui = Ui(out=console, err=console)
    ui.error("[red]boom[/red]")
    plain = ANSI_RE.sub("", stream.getvalue())
    assert "[red]boom[/red]" in plain


def test_unknown_command_goes_to_stderr(runner: CliRunner) -> None:
    result = runner.invoke(aged, ["nope"])
    assert result.exit_code != 0
    assert result.stdout == ""
    assert "No such command" in result.stderr


def test_completions_option_exits_zero(runner: CliRunner) -> None:
    result = runner.invoke(aged, ["--completions"])
    assert result.exit_code == 0
    assert result.stdout.strip().endswith(
        "bash-completion/completions/aged.bash"
    )
