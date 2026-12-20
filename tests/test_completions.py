"""Tests for the bash completion generator and installer."""

from __future__ import annotations

import shlex
import stat
import subprocess
from pathlib import Path

import click
import pytest
from click.testing import CliRunner

from aged import completions
from aged.base import AppGroup
from aged.cli import aged


@click.group(cls=AppGroup, name="demo")
def demo() -> None:
    """Demo command tree."""


@demo.command(name="run")
@click.option("--choice", type=click.Choice(["alpha", "beta"]))
@click.option("--path", type=click.Path())
@click.option("--dir", type=click.Path(file_okay=False))
@click.option("--file", type=click.File())
@click.option("--when", type=click.DateTime())
@click.option("--count", type=int)
@click.option("--tag", multiple=True)
@click.option("-v", "--verbose", count=True)
@click.option("--pair", nargs=2)
@click.option("--point", type=(click.Choice(["a", "b"]), int))
@click.option("--secret-option", hidden=True)
@click.argument("first", type=click.Choice(["one", "two"]))
@click.argument("rest", nargs=-1, type=click.Path())
def run() -> None:
    """Run something."""


@demo.command(name="tuple")
@click.argument(
    "coords",
    type=(click.Choice(["x", "y"]), click.Path()),
)
def tuple_command() -> None:
    """Take a tuple argument."""


@demo.group(name="nested")
def nested() -> None:
    """Nested group."""


@nested.command(name="leaf")
def leaf() -> None:
    """Leaf command."""


@demo.command(name="hidden", hidden=True)
def hidden_command() -> None:
    """Hidden command."""


def _script(tmp_path: Path) -> Path:
    path = tmp_path / "demo.bash"
    path.write_text(
        completions.generate_bash(demo, "demo", "1.2.3"),
        encoding="utf-8",
    )
    return path


def _complete(
    script: Path,
    words: list[str],
    cword: int,
) -> list[str]:
    word_list = " ".join(shlex.quote(word) for word in words)
    program = (
        f"source {shlex.quote(str(script))}\n"
        f"COMP_WORDS=({word_list})\n"
        f"COMP_CWORD={cword}\n"
        "cur=${COMP_WORDS[COMP_CWORD]}\n"
        "prev=${COMP_WORDS[COMP_CWORD-1]}\n"
        '_demo_complete demo "$cur" "$prev"\n'
        'printf "%s\\n" "${COMPREPLY[@]}"\n'
    )
    result = subprocess.run(
        ["bash", "-c", program],
        capture_output=True,
        text=True,
        check=False,
        cwd=script.parent,
    )
    assert result.returncode == 0, result.stderr
    return [line for line in result.stdout.splitlines() if line]


def test_script_has_header_and_register(tmp_path: Path) -> None:
    text = completions.generate_bash(demo, "demo", "1.2.3")
    assert text.startswith("# bash completion for demo 1.2.3")
    assert "overwritten" in text
    assert (
        "complete -o nosort -o bashdefault -o default -F _demo_complete demo"
        in text
    )
    assert "import " not in text


def test_script_passes_bash_syntax(tmp_path: Path) -> None:
    script = _script(tmp_path)
    result = subprocess.run(
        ["bash", "-n", str(script)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_root_subcommands(tmp_path: Path) -> None:
    script = _script(tmp_path)
    replies = _complete(script, ["demo", ""], 1)
    assert {"run", "tuple", "nested"} <= set(replies)
    assert "hidden" not in replies


def test_root_options(tmp_path: Path) -> None:
    script = _script(tmp_path)
    options = _complete(script, ["demo", "-"], 1)
    assert "-h" in options
    assert "--help" in options


def test_command_options_exclude_hidden(tmp_path: Path) -> None:
    script = _script(tmp_path)
    options = _complete(script, ["demo", "run", "--"], 2)
    assert "--choice" in options
    assert "--file" in options
    assert "--verbose" in options
    assert "--secret-option" not in options


def test_short_options_are_offered(tmp_path: Path) -> None:
    script = _script(tmp_path)
    options = _complete(script, ["demo", "run", "-"], 2)
    assert "-v" in options
    assert "-h" in options


def test_choice_completion(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert _complete(script, ["demo", "run", "--choice", ""], 3) == [
        "alpha",
        "beta",
    ]


def test_choice_equals_completion(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert _complete(script, ["demo", "run", "--choice=b"], 2) == [
        "--choice=beta"
    ]


def test_positional_choice_completion(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert {"one", "two"} <= set(_complete(script, ["demo", "run", ""], 2))


def test_file_completion(tmp_path: Path) -> None:
    (tmp_path / "alpha.txt").write_text("a", encoding="utf-8")
    (tmp_path / "adir").mkdir()
    script = _script(tmp_path)
    matches = _complete(script, ["demo", "run", "one", ""], 3)
    assert "alpha.txt" in matches
    assert "adir" in matches


def test_directory_completion(tmp_path: Path) -> None:
    (tmp_path / "alpha.txt").write_text("a", encoding="utf-8")
    (tmp_path / "adir").mkdir()
    script = _script(tmp_path)
    matches = _complete(script, ["demo", "run", "--dir", ""], 3)
    assert "adir" in matches
    assert "alpha.txt" not in matches


def test_file_option_completion(tmp_path: Path) -> None:
    (tmp_path / "alpha.txt").write_text("a", encoding="utf-8")
    script = _script(tmp_path)
    matches = _complete(script, ["demo", "run", "--file", ""], 3)
    assert "alpha.txt" in matches


def test_option_tuple_uses_first_type(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert _complete(script, ["demo", "run", "--point", ""], 3) == ["a", "b"]


def test_parent_options_are_not_offered_in_children(tmp_path: Path) -> None:
    script = _script(tmp_path)
    options = _complete(script, ["demo", "run", "--"], 2)
    assert "--help" in options
    assert "--completions" not in options


def test_datetime_and_number_have_no_suggestions(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert _complete(script, ["demo", "run", "--when", ""], 3) == []
    assert _complete(script, ["demo", "run", "--count", ""], 3) == []


def test_nargs_option_is_skipped(tmp_path: Path) -> None:
    script = _script(tmp_path)
    # --pair consumes two words, so the next slot is the first positional.
    assert {"one", "two"} <= set(
        _complete(script, ["demo", "run", "--pair", "a", "b", ""], 5)
    )


def test_count_flag_does_not_consume_a_value(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert {"one", "two"} <= set(
        _complete(script, ["demo", "run", "-v", ""], 3)
    )


def test_no_options_after_double_dash(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert _complete(script, ["demo", "run", "--", "--"], 3) == []


def test_variadic_positional_keeps_type(tmp_path: Path) -> None:
    (tmp_path / "alpha.txt").write_text("a", encoding="utf-8")
    script = _script(tmp_path)
    matches = _complete(script, ["demo", "run", "one", "two", ""], 4)
    assert "alpha.txt" in matches


def test_tuple_argument_types(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert {"x", "y"} <= set(_complete(script, ["demo", "tuple", ""], 2))


def test_nested_group_dispatch(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert "leaf" in _complete(script, ["demo", "nested", ""], 2)
    assert "--help" in _complete(script, ["demo", "nested", "leaf", "--"], 3)


def test_unknown_and_underscore_free_functions(tmp_path: Path) -> None:
    text = completions.generate_bash(demo, "my-app", "0.1.0")
    assert "_my_app_complete()" in text
    assert (
        "complete -o nosort -o bashdefault -o default -F _my_app_complete my-app"
        in text
    )


def test_completion_dir_precedence_user_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    monkeypatch.setenv("BASH_COMPLETION_USER_DIR", f"{first}:{second}")
    assert completions.completion_path("aged") == (
        first / "completions" / "aged.bash"
    )


def test_completion_dir_skips_empty_entries(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    second = tmp_path / "second"
    monkeypatch.setenv("BASH_COMPLETION_USER_DIR", f":{second}")
    assert completions.completion_path("aged") == (
        second / "completions" / "aged.bash"
    )


def test_completion_dir_falls_back_to_xdg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    data = tmp_path / "data"
    monkeypatch.setenv("BASH_COMPLETION_USER_DIR", ":")
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    assert completions.completion_path("aged") == (
        data / "bash-completion" / "completions" / "aged.bash"
    )


def test_completion_dir_falls_back_to_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    home = tmp_path / "home"
    monkeypatch.delenv("BASH_COMPLETION_USER_DIR", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setenv("HOME", str(home))
    assert completions.completion_path("aged") == (
        home
        / ".local"
        / "share"
        / "bash-completion"
        / "completions"
        / "aged.bash"
    )


def test_install_creates_parents_and_overwrites(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "deep" / "data"
    monkeypatch.setenv("XDG_DATA_HOME", str(data))
    target = data / "bash-completion" / "completions"
    target.mkdir(parents=True)
    existing = target / "aged.bash"
    existing.write_text("old", encoding="utf-8")
    path = completions.install_bash_completion(aged, "aged", "0.1.0")
    assert path == existing
    assert path.read_text("utf-8").startswith("# bash completion for aged")
    assert stat.S_IMODE(path.stat().st_mode) == 0o644


def test_install_stdout_is_only_the_path(
    runner: CliRunner,
) -> None:
    result = runner.invoke(aged, ["--completions"])
    assert result.exit_code == 0
    path = completions.completion_path("aged")
    assert result.stdout == f"{path}\n"
    assert "source" in result.stderr


def test_install_warns_when_bash_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(completions.shutil, "which", lambda _name: None)
    result = CliRunner().invoke(aged, ["--completions"])
    assert result.exit_code == 0
    assert "bash was not found" in result.stderr


def test_install_is_quiet_when_bash_is_available(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(completions.shutil, "which", lambda _name: "/bin/bash")
    result = CliRunner().invoke(aged, ["--completions"])
    assert result.exit_code == 0
    assert "warning:" not in result.stderr


def test_install_removes_legacy_unsuffixed_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("BASH_COMPLETION_USER_DIR", str(tmp_path))
    stale = tmp_path / "completions" / "aged"
    stale.parent.mkdir(parents=True)
    stale.write_text("old\n", encoding="utf-8")

    completions.install_bash_completion(aged, "aged", "0.1.0")

    assert not stale.exists()
