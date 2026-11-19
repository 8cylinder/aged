"""Encrypt, decrypt, compare, and display age files."""

from __future__ import annotations

import difflib
import os
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pyrage import DecryptError, EncryptError, x25519
from pyrage import decrypt as age_decrypt
from pyrage import decrypt_file as age_decrypt_file
from pyrage import encrypt_file as age_encrypt_file
from rich.text import Text

from aged.errors import AgedError
from aged.keys import load_identity
from aged.ui import Ui

SUFFIX = ".age"
BACKUP_SUFFIX = ".bak"


@dataclass(frozen=True)
class Diff:
    """The result of comparing a plain file with its encrypted copy."""

    identical: bool
    lines: tuple[str, ...] = ()


def pair(path: Path) -> tuple[Path, Path]:
    """Return the (plain, encrypted) paths for either naming form."""
    if path.name.endswith(SUFFIX):
        plain_name = path.name[: -len(SUFFIX)]
        if not plain_name:
            raise AgedError(f"invalid file name: {path}")
        return path.with_name(plain_name), path
    return path, path.with_name(path.name + SUFFIX)


def encrypt(
    plain: Path,
    encrypted: Path,
    key: Path,
    ui: Ui,
    *,
    force: bool,
    dry_run: bool,
) -> None:
    """Encrypt plain to encrypted using the key's public key."""
    _require_file(plain, "file")
    identity = load_identity(key)
    recipient = identity.to_public()
    if dry_run:
        ui.info(f"would encrypt {plain} -> {encrypted}")
        return
    _prepare_destination(encrypted, force)
    _write_atomically(
        encrypted,
        lambda tmp: _encrypt_file(plain, tmp, recipient),
    )
    ui.ok(f"encrypted {plain} -> {encrypted}")


def decrypt(
    plain: Path,
    encrypted: Path,
    key: Path,
    ui: Ui,
    *,
    force: bool,
    dry_run: bool,
) -> None:
    """Decrypt encrypted to plain using the key's identity."""
    _require_file(encrypted, "encrypted file")
    identity = load_identity(key)
    if dry_run:
        ui.info(f"would decrypt {encrypted} -> {plain}")
        return
    _prepare_destination(plain, force)
    _write_atomically(
        plain,
        lambda tmp: _decrypt_file(encrypted, tmp, identity),
    )
    ui.ok(f"decrypted {encrypted} -> {plain}")


def compare(plain: Path, encrypted: Path, key: Path) -> Diff:
    """Compare the plain file with the decrypted encrypted file."""
    _require_file(plain, "file")
    _require_file(encrypted, "encrypted file")
    identity = load_identity(key)
    original = _read_bytes(plain)
    decrypted = _decrypt_bytes(encrypted, identity)
    if decrypted == original:
        return Diff(identical=True)
    try:
        before = original.decode("utf-8")
        after = decrypted.decode("utf-8")
    except UnicodeDecodeError:
        return Diff(identical=False)
    lines = tuple(
        difflib.unified_diff(
            before.splitlines(),
            after.splitlines(),
            fromfile=str(plain),
            tofile=f"{plain} (decrypted)",
            lineterm="",
        )
    )
    return Diff(identical=False, lines=lines)


def render_diff(ui: Ui, diff: Diff) -> None:
    """Write a unified diff to stdout through the console."""
    if not diff.lines:
        ui.info("files differ (contents are not UTF-8 text)")
        return
    for line in diff.lines:
        ui.out.print(_diff_line(line), soft_wrap=True)


def view(encrypted: Path, key: Path, ui: Ui) -> None:
    """Write the decrypted file to stdout, using a pager on a terminal."""
    _require_file(encrypted, "encrypted file")
    identity = load_identity(key)
    plaintext = _decrypt_bytes(encrypted, identity)
    if ui.out.is_terminal:
        with ui.out.pager():
            ui.out.print(Text(plaintext.decode("utf-8", errors="replace")))
        return
    _write_raw(plaintext)


def _diff_line(line: str) -> Text:
    text = Text(line)
    if line.startswith(("---", "+++")):
        text.stylize("bold")
    elif line.startswith("@@"):
        text.stylize("cyan")
    elif line.startswith("+"):
        text.stylize("green")
    elif line.startswith("-"):
        text.stylize("red")
    return text


def _require_file(path: Path, label: str) -> None:
    if not path.exists():
        raise AgedError(f"{label} does not exist: {path}")
    if not path.is_file():
        raise AgedError(f"{label} is not a regular file: {path}")


def _prepare_destination(destination: Path, force: bool) -> None:
    if not destination.exists():
        return
    if not force:
        raise AgedError(
            f"destination exists (use --force to replace it): {destination}"
        )
    backup = destination.with_name(destination.name + BACKUP_SUFFIX)
    try:
        os.replace(destination, backup)
    except OSError as exc:
        raise AgedError(
            f"cannot back up {destination} to {backup}: {exc.strerror}"
        ) from exc


def _write_atomically(
    destination: Path, writer: Callable[[Path], None]
) -> None:
    descriptor, tmp_name = tempfile.mkstemp(
        dir=destination.parent,
        prefix=f".{destination.name}.",
        suffix=".tmp",
    )
    os.close(descriptor)
    tmp = Path(tmp_name)
    try:
        writer(tmp)
        os.replace(tmp, destination)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _encrypt_file(
    plain: Path, destination: Path, recipient: x25519.Recipient
) -> None:
    try:
        age_encrypt_file(str(plain), str(destination), [recipient])
    except (EncryptError, OSError) as exc:
        raise AgedError(f"cannot encrypt {plain}: {exc}") from exc


def _decrypt_file(
    encrypted: Path,
    destination: Path,
    identity: x25519.Identity,
) -> None:
    try:
        age_decrypt_file(str(encrypted), str(destination), [identity])
    except (DecryptError, OSError) as exc:
        raise AgedError(f"cannot decrypt {encrypted}: {exc}") from exc


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise AgedError(f"cannot read {path}: {exc.strerror}") from exc


def _decrypt_bytes(encrypted: Path, identity: x25519.Identity) -> bytes:
    try:
        return age_decrypt(_read_bytes(encrypted), [identity])
    except DecryptError as exc:
        raise AgedError(f"cannot decrypt {encrypted}: {exc}") from exc


def _write_raw(data: bytes) -> None:
    stream = sys.stdout
    buffer = getattr(stream, "buffer", None)
    if buffer is not None:
        buffer.write(data)
        buffer.flush()
        return
    stream.write(data.decode("utf-8", errors="replace"))
    stream.flush()
