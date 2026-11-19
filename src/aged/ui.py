"""Console creation and status output."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal

from rich.console import Console
from rich.markup import escape

COLOR_CHOICES = ("auto", "always", "never")


@dataclass(frozen=True)
class Ui:
    """The stdout and stderr consoles for one invocation."""

    out: Console
    err: Console

    def info(self, message: str) -> None:
        """Print an informational message to stdout."""
        self.out.print(escape(message))

    def ok(self, message: str) -> None:
        """Print a success message to stdout."""
        self.out.print(f"[green]ok[/green] {escape(message)}")

    def warning(self, message: str) -> None:
        """Print a warning to stderr."""
        self.err.print(f"[yellow]warning:[/yellow] {escape(message)}")

    def error(self, message: str) -> None:
        """Print an error to stderr."""
        self.err.print(f"[red]error:[/red] {escape(message)}")


def _environment_forces_color() -> bool:
    return bool(os.environ.get("FORCE_COLOR"))


def _environment_disables_color() -> bool:
    return bool(os.environ.get("NO_COLOR")) or os.environ.get("TERM") == "dumb"


def _color_system(force_terminal: bool | None) -> Literal["standard"] | None:
    # TERM=dumb suppresses color detection even when force_terminal is set,
    # so a forced console needs an explicit color system.
    return "standard" if force_terminal else None


def make_ui(mode: str) -> Ui:
    """Build a console pair for one of the --color modes.

    Precedence is --color, then FORCE_COLOR, then NO_COLOR, then TTY
    detection, which the consoles handle themselves.
    """
    force_terminal: bool | None = None
    no_color: bool | None = None

    if mode == "always":
        force_terminal = True
        no_color = False
    elif mode == "never":
        force_terminal = False
        no_color = True
    elif _environment_forces_color():
        force_terminal = True
        no_color = False
    elif _environment_disables_color():
        no_color = True

    out = Console(
        force_terminal=force_terminal,
        no_color=no_color,
        highlight=False,
        color_system=_color_system(force_terminal),
    )
    err = Console(
        stderr=True,
        force_terminal=force_terminal,
        no_color=no_color,
        highlight=False,
        color_system=_color_system(force_terminal),
    )
    return Ui(out=out, err=err)


def click_color(mode: str) -> bool | None:
    """Return the matching click Context.color value."""
    if mode == "always":
        return True
    if mode == "never":
        return False
    return None
