"""SecretProvider backed by files, e.g. Docker secrets mounted under /run/secrets (decision D-4)."""

from __future__ import annotations

import re
from pathlib import Path

from core.errors import InvalidSecretRef, SecretNotFound

# Must start with a letter or digit, so "." and ".." can never match. No path separators.
_REF_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


class FileSecretProvider:
    def __init__(self, base_dir: Path | str = "/run/secrets") -> None:
        self._base = Path(base_dir).resolve()

    def get(self, secret_ref: str) -> bytes:
        """Return the exact file bytes. A trailing newline is NOT stripped (HMAC keys are exact)."""
        if not isinstance(secret_ref, str) or not _REF_PATTERN.fullmatch(secret_ref):
            raise InvalidSecretRef("secret reference has an invalid format")
        path = (self._base / secret_ref).resolve()
        if not path.is_relative_to(self._base):
            raise InvalidSecretRef("secret reference escapes the secrets directory")
        try:
            return path.read_bytes()
        except (FileNotFoundError, IsADirectoryError):
            raise SecretNotFound(f"secret {secret_ref!r} not found") from None
