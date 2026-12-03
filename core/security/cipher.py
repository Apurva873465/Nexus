"""At-rest encryption for provider API keys.

Provider API keys are persisted to the git-ignored project ``.env``. To keep
them unreadable on disk we wrap each value in an authenticated Fernet token
before writing it, and transparently unwrap it when the application loads its
configuration.

Design
------
* A single symmetric key is generated on first use and stored in a git-ignored
  ``*.key`` file inside the project (never committed, never logged).
* Encrypted values carry an :data:`ENCRYPTED_PREFIX` (``enc:v1:``) so ciphertext
  can be told apart from legacy plaintext. Any value without the prefix is
  treated as plaintext and passed through unchanged, which makes migration from
  an existing plaintext ``.env`` seamless.
* Crypto is delegated to the ``cryptography`` package (Fernet = AES-128-CBC +
  HMAC-SHA256, authenticated). The module is small and independently testable.
"""

from __future__ import annotations

import os
from pathlib import Path

try:  # pragma: no cover - the import branch is trivial to cover indirectly
    from cryptography.fernet import Fernet, InvalidToken

    _BACKEND_AVAILABLE = True
except ImportError:  # pragma: no cover - only when the optional dep is absent
    Fernet = None  # type: ignore[assignment]
    InvalidToken = Exception  # type: ignore[assignment,misc]
    _BACKEND_AVAILABLE = False


#: Prefix marking a value as an encrypted token (versioned for future schemes).
ENCRYPTED_PREFIX = "enc:v1:"

#: Restrictive permission bits applied to the generated key file (best effort).
_KEY_FILE_MODE = 0o600


class SecretCipherError(RuntimeError):
    """Raised when a secret cannot be encrypted, decrypted or key-loaded."""


def _require_backend() -> None:
    if not _BACKEND_AVAILABLE:
        raise SecretCipherError(
            "The 'cryptography' package is required for at-rest secret "
            "encryption. Install it with 'pip install cryptography'."
        )


class SecretCipher:
    """Encrypt and decrypt short secrets with a project-local Fernet key."""

    def __init__(self, key: str | bytes) -> None:
        _require_backend()
        raw = key.encode("ascii") if isinstance(key, str) else key
        try:
            self._fernet = Fernet(raw)
        except (ValueError, TypeError) as exc:
            raise SecretCipherError("Invalid encryption key.") from exc

    # -- construction -----------------------------------------------------
    @staticmethod
    def is_encrypted(value: str | None) -> bool:
        """True if *value* carries the encrypted-token prefix."""
        return bool(value) and value.startswith(ENCRYPTED_PREFIX)

    @classmethod
    def generate_key(cls) -> str:
        """Return a fresh, urlsafe-base64 Fernet key."""
        _require_backend()
        return Fernet.generate_key().decode("ascii")

    @classmethod
    def from_key_file(cls, path: str | Path, *, create: bool = True) -> "SecretCipher":
        """Load the key from *path*, generating and persisting one if missing."""
        key_path = Path(path)
        if key_path.exists():
            key = key_path.read_text(encoding="utf-8").strip()
            if key:
                return cls(key)
            if not create:
                raise SecretCipherError(f"Encryption key file is empty: {key_path}")
        elif not create:
            raise SecretCipherError(f"Encryption key file not found: {key_path}")

        key_path.parent.mkdir(parents=True, exist_ok=True)
        key = cls.generate_key()
        key_path.write_text(key + "\n", encoding="utf-8")
        try:
            os.chmod(key_path, _KEY_FILE_MODE)
        except OSError:  # pragma: no cover - Windows / restricted filesystems
            pass
        return cls(key)

    # -- operations -------------------------------------------------------
    def encrypt(self, plaintext: str) -> str:
        """Return a prefixed, authenticated ciphertext token for *plaintext*."""
        token = self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")
        return ENCRYPTED_PREFIX + token

    def decrypt(self, value: str) -> str:
        """Decrypt *value*; plaintext (unprefixed) input is returned unchanged."""
        if not self.is_encrypted(value):
            return value
        token = value[len(ENCRYPTED_PREFIX) :]
        try:
            return self._fernet.decrypt(token.encode("ascii")).decode("utf-8")
        except InvalidToken as exc:
            raise SecretCipherError(
                "Stored secret could not be decrypted (wrong or rotated key)."
            ) from exc
