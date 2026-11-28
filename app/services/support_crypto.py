from __future__ import annotations

import base64
import hashlib
import os
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings


CURRENT_KEY_VERSION = 1


def _key_for_version(version: int) -> bytes:
    if version != CURRENT_KEY_VERSION:
        raise ValueError(f"Unsupported support message key version: {version}")

    configured = settings.support_message_encryption_key
    if configured:
        try:
            key = base64.urlsafe_b64decode(configured.get_secret_value().encode())
        except ValueError as exc:
            raise RuntimeError("SUPPORT_MESSAGE_ENCRYPTION_KEY must be URL-safe base64") from exc
        if len(key) != 32:
            raise RuntimeError("SUPPORT_MESSAGE_ENCRYPTION_KEY must decode to 32 bytes")
        return key

    # Development/legacy fallback. Production must configure a dedicated key.
    # Domain separation prevents this derived key from being reused as a JWT key.
    return hashlib.sha256(
        b"concert-map/support-message-encryption/v1/" +
        settings.jwt_secret_key.get_secret_value().encode()
    ).digest()


def message_aad(chat_id: int, client_message_id: UUID) -> bytes:
    return f"support_message:{chat_id}:{client_message_id}".encode("ascii")


def encrypt_message(text: str, chat_id: int, client_message_id: UUID) -> tuple[bytes, int]:
    key_version = CURRENT_KEY_VERSION
    nonce = os.urandom(12)
    ciphertext = AESGCM(_key_for_version(key_version)).encrypt(
        nonce,
        text.encode("utf-8"),
        message_aad(chat_id, client_message_id),
    )
    return nonce + ciphertext, key_version


def decrypt_message(ciphertext: bytes, key_version: int, chat_id: int, client_message_id: UUID) -> str:
    if len(ciphertext) < 12:
        raise ValueError("Invalid encrypted support message")
    plaintext = AESGCM(_key_for_version(key_version)).decrypt(
        ciphertext[:12],
        ciphertext[12:],
        message_aad(chat_id, client_message_id),
    )
    return plaintext.decode("utf-8")
