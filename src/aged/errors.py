"""User-facing errors."""

from __future__ import annotations


class AgedError(Exception):
    """An error that should be reported to the user and exit nonzero."""
