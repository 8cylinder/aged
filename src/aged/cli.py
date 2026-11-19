"""Command-line interface."""

from __future__ import annotations

from collections.abc import Callable
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import click

from aged import completions, vault
from aged.base import AppGroup
from aged.keys import create_key
from aged.paths import key_path
from aged.ui import COLOR_CHOICES, Ui, click_color, make_ui


class KeyOption(click.Option):
    """Show the effective key path in --help."""

    def get_help_record(self, ctx: click.Context) -> tuple[str, str] | None:
        record = super().get_help_record(ctx)
        if record is None:
            return None
        name, text = record
        return name, f"{text} [default: {key_path()}]"


def key_option[F: Callable[..., object]](function: F) -> F:
    """Add the shared -k/--key option to a command."""
    decorator = click.option(
        "-k",
        "--key",
        type=click.Path(dir_okay=False, path_type=Path),
        default=None,
        metavar="PATH",
        cls=KeyOption,
        help="Age secret key file to use.",
    )
    return decorator(function)


def _resolve_key(key: Path | None) -> Path:
    return key if key is not None else key_path()


def _completions_callback(
    ctx: click.Context, _param: click.Parameter, value: bool
) -> None:
    if not value or ctx.resilient_parsing:
        return
    group = ctx.command
    if not isinstance(group, click.Group):
        raise click.ClickException("--completions requires a command group")
    name = ctx.info_name or "aged"
    try:
        dist_version = version(name)
    except PackageNotFoundError as exc:
        raise click.ClickException(
            f"cannot determine the installed version: {exc}"
        ) from exc
    completions.install_bash_completion(group, name, dist_version)
    ctx.exit()


@click.group(cls=AppGroup, no_args_is_help=True)
@click.version_option(package_name="aged", prog_name="aged")
@click.option(
    "--color",
    type=click.Choice(COLOR_CHOICES, case_sensitive=False),
    default="auto",
    show_default=True,
    help="Control colored output.",
)
@click.option(
    "--completions",
    is_flag=True,
    is_eager=True,
    expose_value=False,
    callback=_completions_callback,
    help="Write bash completions and exit.",
)
@click.pass_context
def aged(ctx: click.Context, color: str) -> None:
    """Keep a file encrypted at rest while you edit it in the clear.

    \b
    Examples:
      aged keygen
      aged encrypt notes.txt
      aged decrypt notes.txt
      aged diff notes.txt
      aged view notes.txt

    \b
    The plain file stays on disk in the clear; encrypted files use the
    .age suffix and the key file lives in the app's config directory.
    """
    ui = make_ui(color)
    ctx.obj = ui
    ctx.color = click_color(color)


@aged.command()
@key_option
@click.pass_obj
def keygen(ui: Ui, key: Path | None) -> None:
    """Create a new age key file."""
    path = _resolve_key(key)
    public = create_key(path)
    ui.ok(f"wrote key to {path}")
    ui.info(f"public key: {public}")


@aged.command()
@click.argument("filename", type=click.Path(path_type=Path))
@key_option
@click.option(
    "-f",
    "--force",
    is_flag=True,
    help="Back up an existing destination to <name>.bak and replace it.",
)
@click.option(
    "-d",
    "--dry-run",
    is_flag=True,
    help="Report what would happen and change nothing.",
)
@click.pass_obj
def encrypt(
    ui: Ui,
    filename: Path,
    key: Path | None,
    force: bool,
    dry_run: bool,
) -> None:
    """Encrypt FILENAME to FILENAME.age."""
    plain, encrypted = vault.pair(filename)
    vault.encrypt(
        plain,
        encrypted,
        _resolve_key(key),
        ui,
        force=force,
        dry_run=dry_run,
    )


@aged.command()
@click.argument("filename", type=click.Path(path_type=Path))
@key_option
@click.option(
    "-f",
    "--force",
    is_flag=True,
    help="Back up an existing destination to <name>.bak and replace it.",
)
@click.option(
    "-d",
    "--dry-run",
    is_flag=True,
    help="Report what would happen and change nothing.",
)
@click.pass_obj
def decrypt(
    ui: Ui,
    filename: Path,
    key: Path | None,
    force: bool,
    dry_run: bool,
) -> None:
    """Decrypt FILENAME.age to FILENAME."""
    plain, encrypted = vault.pair(filename)
    vault.decrypt(
        plain,
        encrypted,
        _resolve_key(key),
        ui,
        force=force,
        dry_run=dry_run,
    )


@aged.command()
@click.argument("filename", type=click.Path(path_type=Path))
@key_option
@click.pass_context
def diff(
    ctx: click.Context,
    filename: Path,
    key: Path | None,
) -> None:
    """Show how FILENAME differs from the encrypted copy."""
    ui: Ui | None = ctx.find_object(Ui)
    if ui is None:  # pragma: no cover - the group always sets this
        raise click.ClickException("no console is available")
    plain, encrypted = vault.pair(filename)
    result = vault.compare(plain, encrypted, _resolve_key(key))
    if result.identical:
        ui.ok(f"{plain} matches the encrypted copy")
        return
    vault.render_diff(ui, result)
    ui.warning(f"{plain} does not match the encrypted copy")
    ctx.exit(1)


@aged.command()
@click.argument("filename", type=click.Path(path_type=Path))
@key_option
@click.pass_obj
def view(ui: Ui, filename: Path, key: Path | None) -> None:
    """Write the decrypted contents of FILENAME to stdout."""
    _plain, encrypted = vault.pair(filename)
    vault.view(encrypted, _resolve_key(key), ui)


def main() -> None:
    """Run the command-line interface."""
    aged(prog_name="aged")
