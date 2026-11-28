"""Encrypt support message bodies at rest.

The migration reads the existing plaintext column once, encrypts it with the
application key, and removes the plaintext column before completing.
"""

from __future__ import annotations

import base64
import hashlib
import os
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


revision: str = "f4a1b2c3d4e5"
down_revision: Union[str, Sequence[str], None] = "8bf13f01d22c"
branch_labels = None
depends_on = None


def _key() -> bytes:
    configured = os.getenv("SUPPORT_MESSAGE_ENCRYPTION_KEY")
    if configured:
        key = base64.urlsafe_b64decode(configured.encode())
    else:
        secret = os.environ["JWT_SECRET_KEY"]
        key = hashlib.sha256(
            b"concert-map/support-message-encryption/v1/" + secret.encode()
        ).digest()
    if len(key) != 32:
        raise RuntimeError("SUPPORT_MESSAGE_ENCRYPTION_KEY must decode to 32 bytes")
    return key


def _aad(chat_id: int, client_message_id) -> bytes:
    return f"support_message:{chat_id}:{client_message_id}".encode("ascii")


def upgrade() -> None:
    op.add_column("support_messages", sa.Column("ciphertext", sa.LargeBinary(), nullable=True))
    op.add_column(
        "support_messages",
        sa.Column("key_version", sa.Integer(), server_default="1", nullable=True),
    )

    messages = sa.table(
        "support_messages",
        sa.column("id", sa.BigInteger()),
        sa.column("chat_id", sa.Integer()),
        sa.column("client_message_id", sa.UUID()),
        sa.column("body", sa.Text()),
        sa.column("ciphertext", sa.LargeBinary()),
        sa.column("key_version", sa.Integer()),
    )
    connection = op.get_bind()
    key = _key()
    rows = connection.execute(
        sa.select(
            messages.c.id,
            messages.c.chat_id,
            messages.c.client_message_id,
            messages.c.body,
        ).where(messages.c.ciphertext.is_(None))
    ).mappings()

    for row in rows:
        nonce = os.urandom(12)
        encrypted = AESGCM(key).encrypt(
            nonce,
            row["body"].encode("utf-8"),
            _aad(row["chat_id"], row["client_message_id"]),
        )
        connection.execute(
            messages.update()
            .where(messages.c.id == row["id"])
            .values(ciphertext=nonce + encrypted, key_version=1)
        )

    op.alter_column("support_messages", "ciphertext", nullable=False)
    op.alter_column("support_messages", "key_version", nullable=False)
    op.drop_column("support_messages", "body")


def downgrade() -> None:
    op.add_column("support_messages", sa.Column("body", sa.Text(), nullable=True))
    messages = sa.table(
        "support_messages",
        sa.column("id", sa.BigInteger()),
        sa.column("chat_id", sa.Integer()),
        sa.column("client_message_id", sa.UUID()),
        sa.column("body", sa.Text()),
        sa.column("ciphertext", sa.LargeBinary()),
        sa.column("key_version", sa.Integer()),
    )
    connection = op.get_bind()
    key = _key()
    rows = connection.execute(
        sa.select(
            messages.c.id,
            messages.c.chat_id,
            messages.c.client_message_id,
            messages.c.ciphertext,
        )
    ).mappings()
    for row in rows:
        plaintext = AESGCM(key).decrypt(
            row["ciphertext"][:12],
            row["ciphertext"][12:],
            _aad(row["chat_id"], row["client_message_id"]),
        ).decode("utf-8")
        connection.execute(
            messages.update().where(messages.c.id == row["id"]).values(body=plaintext)
        )

    op.alter_column("support_messages", "body", nullable=False)
    op.drop_column("support_messages", "key_version")
    op.drop_column("support_messages", "ciphertext")
