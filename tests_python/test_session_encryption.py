from __future__ import annotations

from typing import Any

import pytest

from starry_py.security.encryption import (
    OAuthEncryptionConfigurationError,
    decrypt_oauth_secret,
    encrypt_oauth_secret,
    get_oauth_encryption_key,
)


def test_oauth_encryption_key_uses_legacy_derivation_order() -> None:
    from hashlib import sha256

    sample_credential = "shared-oauth-secret"
    expected = sha256(b"starry-discord-oauth-v1:" + sample_credential.encode()).digest()
    assert get_oauth_encryption_key(
        {"SESSION_ENCRYPTION_KEY": sample_credential}
    ) == expected
    assert get_oauth_encryption_key(
        {"CLIENT_SECRET": sample_credential}
    ) == expected


def test_oauth_encryption_requires_secret_material() -> None:
    with pytest.raises(OAuthEncryptionConfigurationError):
        get_oauth_encryption_key({})
    with pytest.raises(OAuthEncryptionConfigurationError):
        encrypt_oauth_secret("token", env={})


def test_oauth_secret_encrypts_and_decrypts_in_legacy_wire_format() -> None:
    env = {"SESSION_ENCRYPTION_KEY": "integration-test-secret"}
    nonce = bytes.fromhex("000102030405060708090a0b")
    encrypted = encrypt_oauth_secret("discord-refresh-token", env=env, nonce=nonce)

    assert encrypted is not None
    version, nonce_hex, tag_hex, ciphertext_hex = encrypted.split(":")
    assert version == "v1"
    assert nonce_hex == nonce.hex()
    assert len(tag_hex) == 32
    assert decrypt_oauth_secret(encrypted, env=env) == "discord-refresh-token"


def test_oauth_secret_rejects_tampering_and_wrong_key() -> None:
    env = {"SESSION_ENCRYPTION_KEY": "right-key"}
    encrypted = encrypt_oauth_secret("refresh-token", env=env)
    assert encrypted is not None

    with pytest.raises(ValueError, match="fresh login"):
        decrypt_oauth_secret(encrypted, env={"SESSION_ENCRYPTION_KEY": "wrong-key"})

    version, nonce, tag, cipher = encrypted.split(":")
    changed = cipher[:-2] + ("00" if cipher[-2:] != "00" else "01")
    with pytest.raises(ValueError, match="fresh login"):
        decrypt_oauth_secret(":".join((version, nonce, tag, changed)), env=env)


@pytest.mark.parametrize("invalid", ["", None, 123, "v2:aa:bb:cc", "v1:bad:tag:data"])
def test_oauth_decryption_rejects_invalid_payloads(invalid: Any) -> None:
    if not invalid or not isinstance(invalid, str):
        assert decrypt_oauth_secret(invalid, env={"SESSION_ENCRYPTION_KEY": "key"}) is None
    else:
        with pytest.raises(ValueError, match="fresh login"):
            decrypt_oauth_secret(invalid, env={"SESSION_ENCRYPTION_KEY": "key"})


def test_encrypt_empty_value_matches_legacy_null_behavior() -> None:
    assert encrypt_oauth_secret("", env={}) is None
    assert decrypt_oauth_secret("", env={}) is None
