"""Encryption for secrets held at rest.

Admin-maintained configuration includes real credentials — the SMTP relay
password and every user's TOTP seed. Those must never sit in the SQLite file in
the clear, because that file is the household backup artefact.

The key is derived (PBKDF2-HMAC-SHA256) from ``secret_encryption_key`` when set,
otherwise from ``session_secret``, so a zero-config deployment still encrypts.
Rotating either value makes previously stored ciphertext undecryptable by
design; callers surface that as "re-enter the secret", never as a crash.

Values that were never encrypted (e.g. a password supplied through the
environment) round-trip unchanged, so config can move into the DB gradually.
"""

from __future__ import annotations

import base64
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

# Marks a value this module produced. Anything without it is treated as plaintext.
_PREFIX = "fernet:v1:"

# A fixed salt is correct here: the input is a deployment secret, not a password
# database, and the derivation must be deterministic across restarts.
_SALT = b"iknow.secret-encryption.v1"
_ITERATIONS = 200_000


class SecretDecryptionError(RuntimeError):
    """Raised when stored ciphertext cannot be read with the current key."""


@lru_cache(maxsize=4)
def _fernet_for(key_material: str) -> Fernet:
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=_SALT,
        iterations=_ITERATIONS,
    )
    return Fernet(base64.urlsafe_b64encode(kdf.derive(key_material.encode("utf-8"))))


def _key_material() -> str:
    from edututor_api.config import settings

    return settings.secret_encryption_key or settings.session_secret


def is_encrypted(value: str | None) -> bool:
    """True when ``value`` was produced by :func:`encrypt_secret`."""

    return bool(value) and str(value).startswith(_PREFIX)


def encrypt_secret(plaintext: str | None) -> str | None:
    """Encrypt a secret for storage. ``None`` and empty strings pass through."""

    if not plaintext:
        return plaintext
    if is_encrypted(plaintext):
        return plaintext
    token = _fernet_for(_key_material()).encrypt(plaintext.encode("utf-8"))
    return _PREFIX + token.decode("ascii")


def decrypt_secret(stored: str | None) -> str | None:
    """Decrypt a stored secret.

    Values without the marker prefix are returned unchanged so environment-sourced
    configuration keeps working. Raises :class:`SecretDecryptionError` when the
    marker is present but the key no longer matches.
    """

    if not stored:
        return stored
    if not is_encrypted(stored):
        return stored
    raw = stored[len(_PREFIX) :].encode("ascii")
    try:
        return _fernet_for(_key_material()).decrypt(raw).decode("utf-8")
    except InvalidToken as exc:
        raise SecretDecryptionError(
            "stored secret could not be decrypted with the current key; re-enter it"
        ) from exc
