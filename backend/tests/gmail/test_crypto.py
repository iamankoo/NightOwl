"""Tests for at-rest Gmail token encryption - no plaintext storage, no
silent fallback to an unconfigured/weak key."""
import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings
from app.core.crypto import (
    TokenCipher,
    TokenDecryptionError,
    TokenEncryptionNotConfiguredError,
)


def settings_with_key(key: str | None = None) -> Settings:
    return Settings(
        database_url="mysql+asyncmy://nightowl:adminnightowl@localhost:3306/nightowl",
        gmail_token_encryption_key=key,
    )


def test_encrypt_decrypt_roundtrip():
    key = Fernet.generate_key().decode()
    cipher = TokenCipher(settings_with_key(key))
    ciphertext = cipher.encrypt("ya29.a0Ar-fake-access-token")
    assert ciphertext != "ya29.a0Ar-fake-access-token"
    assert cipher.decrypt(ciphertext) == "ya29.a0Ar-fake-access-token"


def test_encrypt_without_key_raises():
    cipher = TokenCipher(settings_with_key(None))
    with pytest.raises(TokenEncryptionNotConfiguredError):
        cipher.encrypt("some-token")


def test_decrypt_without_key_raises():
    cipher = TokenCipher(settings_with_key(None))
    with pytest.raises(TokenEncryptionNotConfiguredError):
        cipher.decrypt("anything")


def test_decrypt_with_wrong_key_fails_loudly():
    encrypt_cipher = TokenCipher(settings_with_key(Fernet.generate_key().decode()))
    ciphertext = encrypt_cipher.encrypt("secret-token")

    wrong_cipher = TokenCipher(settings_with_key(Fernet.generate_key().decode()))
    with pytest.raises(TokenDecryptionError):
        wrong_cipher.decrypt(ciphertext)


def test_ciphertext_never_contains_the_plaintext_token():
    key = Fernet.generate_key().decode()
    cipher = TokenCipher(settings_with_key(key))
    plaintext = "ya29.super-secret-access-token-value"
    ciphertext = cipher.encrypt(plaintext)
    assert plaintext not in ciphertext
