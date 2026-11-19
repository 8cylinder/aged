"""Reading and creating age key files."""

from __future__ import annotations

import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from pyrage import IdentityError, x25519

from aged.errors import AgedError
from aged.paths import ensure_private_parent

SECRET_PREFIX = "AGE-SECRET-KEY-1"


def load_identity(path: Path) -> x25519.Identity:
    """Read an age X25519 identity from a key file."""
    if not path.exists():
        raise AgedError(f"key file does not exist: {path}")
    if not path.is_file():
        raise AgedError(f"key file is not a regular file: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise AgedError(f"cannot read key file {path}: {exc.strerror}") from exc
    except UnicodeDecodeError as exc:
        raise AgedError(f"key file is not valid UTF-8: {path}") from exc
    for line in text.splitlines():
        candidate = line.strip()
        if candidate.startswith(SECRET_PREFIX):
            return _identity_from_str(candidate, path)
    raise AgedError(f"no {SECRET_PREFIX}... line found in key file: {path}")


def _identity_from_str(value: str, path: Path) -> x25519.Identity:
    try:
        return x25519.Identity.from_str(value)
    except IdentityError as exc:
        raise AgedError(f"invalid key in {path}: {exc}") from exc


def public_key(identity: x25519.Identity) -> str:
    """Return the age public key for an identity."""
    return str(identity.to_public())


def _key_file_text(secret: str, public: str) -> str:
    created = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"# created: {created}\n# public key: {public}\n{secret}\n"


def create_key(path: Path) -> str:
    """Create a new key file and return its public key."""
    if path.exists():
        raise AgedError(f"key file already exists: {path}")
    identity = x25519.Identity.generate()
    secret = str(identity)
    public = public_key(identity)
    try:
        _write_new_file(path, _key_file_text(secret, public))
    except OSError as exc:
        raise AgedError(
            f"cannot write key file {path}: {exc.strerror}"
        ) from exc
    return public


def _write_new_file(path: Path, text: str) -> None:
    ensure_private_parent(path)
    descriptor, tmp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    tmp = Path(tmp_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(tmp, path)
        except FileExistsError as exc:
            raise AgedError(f"key file already exists: {path}") from exc
    finally:
        tmp.unlink(missing_ok=True)


def read_key_public(path: Path) -> str:
    """Return the public key stored in a key file."""
    return public_key(load_identity(path))
