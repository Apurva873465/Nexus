"""Phase 12 tests: at-rest encryption of provider API keys."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.security import ENCRYPTED_PREFIX, SecretCipher, SecretCipherError


def test_encrypt_decrypt_roundtrip():
    cipher = SecretCipher(SecretCipher.generate_key())
    token = cipher.encrypt("gsk_super_secret")
    assert token.startswith(ENCRYPTED_PREFIX)
    assert "gsk_super_secret" not in token
    assert cipher.decrypt(token) == "gsk_super_secret"


def test_is_encrypted_detects_prefix():
    assert SecretCipher.is_encrypted(ENCRYPTED_PREFIX + "abc") is True
    assert SecretCipher.is_encrypted("plain-value") is False
    assert SecretCipher.is_encrypted("") is False
    assert SecretCipher.is_encrypted(None) is False


def test_decrypt_passes_plaintext_through():
    cipher = SecretCipher(SecretCipher.generate_key())
    assert cipher.decrypt("legacy-plaintext-key") == "legacy-plaintext-key"


def test_from_key_file_creates_and_reuses_key(tmp_path: Path):
    key_path = tmp_path / "database" / "secret.key"
    first = SecretCipher.from_key_file(key_path)
    assert key_path.exists()

    token = first.encrypt("value-1")
    # A second load (e.g. next application start) reuses the same key.
    second = SecretCipher.from_key_file(key_path)
    assert second.decrypt(token) == "value-1"


def test_from_key_file_missing_without_create(tmp_path: Path):
    with pytest.raises(SecretCipherError):
        SecretCipher.from_key_file(tmp_path / "missing.key", create=False)


def test_decrypt_with_wrong_key_raises():
    token = SecretCipher(SecretCipher.generate_key()).encrypt("secret")
    other = SecretCipher(SecretCipher.generate_key())
    with pytest.raises(SecretCipherError):
        other.decrypt(token)


def test_invalid_key_raises():
    with pytest.raises(SecretCipherError):
        SecretCipher("not-a-valid-fernet-key")
