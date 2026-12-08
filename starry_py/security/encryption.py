"""AES-256-GCM compatibility for Starry's encrypted Discord OAuth tokens."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


_KEY_PREFIX = b"starry-discord-oauth-v1:"
_VERSION = "v1"
_NONCE_SIZE = 12
_TAG_SIZE = 16


class OAuthEncryptionConfigurationError(RuntimeError):
    """Raised when no configured key material is available."""


def get_oauth_encryption_key(env: Mapping[str, str] | None = None) -> bytes:
    """Derive the same 32-byte key as the legacy Node.js implementation."""
    values = os.environ if env is None else env
    secret = (
        values.get("SESSION_ENCRYPTION_KEY")
        or values.get("CLIENT_SECRET")
        or values.get("DISCORD_CLIENT_SECRET")
    )
    if not isinstance(secret, str) or not secret:
        raise OAuthEncryptionConfigurationError(
            "Dashboard OAuth encryption is not configured. Please contact the bot owner."
        )
    return hashlib.sha256(_KEY_PREFIX + secret.encode("utf-8")).digest()


def encrypt_oauth_secret(
    value: object,
    *,
    env: Mapping[str, str] | None = None,
    nonce: bytes | None = None,
) -> str | None:
    """Encrypt a value into legacy-compatible v1:nonce:tag:ciphertext hex format."""
    if not value:
        return None
    iv = os.urandom(_NONCE_SIZE) if nonce is None else nonce
    if not isinstance(iv, bytes) or len(iv) != _NONCE_SIZE:
        raise ValueError("AES-GCM nonce must be exactly 12 bytes")

    encrypted = AESGCM(get_oauth_encryption_key(env)).encrypt(
        iv,
        str(value).encode("utf-8"),
        None,
    )
    ciphertext, tag = encrypted[:-_TAG_SIZE], encrypted[-_TAG_SIZE:]
    return ":".join((_VERSION, iv.hex(), tag.hex(), ciphertext.hex()))


def decrypt_oauth_secret(
    value: object,
    *,
    env: Mapping[str, str] | None = None,
) -> str | None:
    """Decrypt and authenticate a legacy-compatible OAuth secret payload."""
    if not value or not isinstance(value, str):
        return None

    parts = value.split(":")
    if len(parts) != 4:
        raise ValueError("Stored Discord session needs a fresh login.")
    version, iv_hex, tag_hex, data_hex = parts
    if version != _VERSION:
        raise ValueError("Stored Discord session needs a fresh login.")

    try:
        iv = bytes.fromhex(iv_hex)
        tag = bytes.fromhex(tag_hex)
        ciphertext = bytes.fromhex(data_hex)
    except ValueError as exc:
        raise ValueError("Stored Discord session needs a fresh login.") from exc

    if len(iv) != _NONCE_SIZE or len(tag) != _TAG_SIZE:
        raise ValueError("Stored Discord session needs a fresh login.")

    try:
        plaintext = AESGCM(get_oauth_encryption_key(env)).decrypt(
            iv,
            ciphertext + tag,
            None,
        )
        return plaintext.decode("utf-8")
    except Exception as exc:
        raise ValueError("Stored Discord session needs a fresh login.") from exc
