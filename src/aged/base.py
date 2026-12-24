"""Reusable click base classes."""

from __future__ import annotations

from typing import Any

import click

from aged.errors import AgedError
from aged.ui import Ui


def _help_context_settings(kwargs: dict[str, Any]) -> dict[str, Any]:
    context_settings = dict(kwargs.pop("context_settings", {}) or {})
    context_settings.setdefault("help_option_names", ["-h", "--help"])
    return context_settings


class AppCommand(click.Command):
    """A leaf command that reports AgedError cleanly."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:  # ruff: ignore[any-type]
        context_settings = _help_context_settings(kwargs)
        super().__init__(*args, context_settings=context_settings, **kwargs)

    def invoke(self, ctx: click.Context) -> Any:  # ruff: ignore[any-type]
        try:
            return super().invoke(ctx)
        except AgedError as exc:
            ui = ctx.find_object(Ui)
            if ui is None:
                raise click.ClickException(str(exc)) from exc
            ui.error(str(exc))
            raise click.exceptions.Exit(1) from exc


class AppGroup(click.Group):
    """A command group that uses the app classes for its children."""

    command_class = AppCommand
    group_class = type

    def __init__(self, *args: Any, **kwargs: Any) -> None:  # ruff: ignore[any-type]
        context_settings = _help_context_settings(kwargs)
        super().__init__(*args, context_settings=context_settings, **kwargs)
