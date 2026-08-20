"""Encrypts Gmail OAuth token material at rest (see
app/models/gmail_connection.py). Uses Fernet (AES-128-CBC + HMAC,
`cryptography` package) keyed from Settings.gmail_token_encryption_key -
never a hardcoded key. Connecting Gmail without a key configured fails
loudly (TokenEncryptionNotConfiguredError) rather than silently storing
tokens in plaintext.
"""
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import Settings


class TokenEncryptionNotConfiguredError(Exception):
    """GMAIL_TOKEN_ENCRYPTION_KEY is not set - see .env.example for how
    to generate one."""


class TokenDecryptionError(Exception):
    """Stored ciphertext could not be decrypted with the configured key
    (wrong/rotated key, or corrupted data) - never silently returns
    garbage as if it were a valid token."""


class TokenCipher:
    def __init__(self, settings: Settings):
        if not settings.gmail_token_encryption_key:
            self._fernet: Fernet | None = None
        else:
            self._fernet = Fernet(settings.gmail_token_encryption_key.encode("utf-8"))

    def encrypt(self, plaintext: str) -> str:
        if self._fernet is None:
            raise TokenEncryptionNotConfiguredError(
                "GMAIL_TOKEN_ENCRYPTION_KEY is not configured - cannot securely store a Gmail token. "
                "Generate one with: python -c \"from cryptography.fernet import Fernet; "
                'print(Fernet.generate_key().decode())"'
            )
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        if self._fernet is None:
            raise TokenEncryptionNotConfiguredError("GMAIL_TOKEN_ENCRYPTION_KEY is not configured.")
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise TokenDecryptionError("Stored Gmail token could not be decrypted.") from exc
