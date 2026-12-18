"""decode HTML entities and strip tags in stored event and news text

Revision ID: j1a2b3c4d5e6
Revises: i1a2b3c4d5e6
"""

import html
import re
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "j1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "i1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Колонки, куда раньше попадал сырой текст Timepad и ручной ввод.
COLUMNS = {
    "events": ("title", "artist_name", "place_name", "source_address", "city"),
    "news": ("title",),
}
_TAG = re.compile(r"</?[a-zA-Z][^>]*>|<!--.*?-->", re.DOTALL)


def _clean(value: str) -> str:
    # Копия app.core.text.clean_text: миграция не должна зависеть от кода приложения.
    text = value
    for _ in range(3):
        decoded = html.unescape(text)
        if decoded == text:
            break
        text = decoded
    text = _TAG.sub(" ", text).replace("\xa0", " ")
    return " ".join(text.split())


def upgrade() -> None:
    bind = op.get_bind()
    for table, columns in COLUMNS.items():
        for column in columns:
            rows = bind.execute(
                sa.text(f"SELECT id, {column} FROM {table} WHERE {column} ~ '[&<]'")
            ).all()
            for row_id, value in rows:
                cleaned = _clean(value)
                if cleaned == value:
                    continue
                # Пустой результат допустим только для необязательных колонок.
                if not cleaned and column in ("title",):
                    continue
                bind.execute(
                    sa.text(f"UPDATE {table} SET {column} = :value WHERE id = :id"),
                    {"value": cleaned or None, "id": row_id},
                )


def downgrade() -> None:
    # Исходные сущности не восстановить, а очищенный текст остаётся корректным.
    pass
