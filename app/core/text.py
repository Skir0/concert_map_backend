"""Очистка внешнего текста от HTML-сущностей и тегов."""
import html
import re

_TAG = re.compile(r"</?[a-zA-Z][^>]*>|<!--.*?-->", re.DOTALL)
_SPACES = re.compile(r"[^\S\n]+")
_MAX_UNESCAPE_PASSES = 3


def clean_text(value: str, *, keep_newlines: bool = False) -> str:
    """Возвращает обычный текст: без сущностей (`&quot;`), тегов и лишних пробелов.

    Timepad присылает названия с HTML-сущностями, иногда экранированными дважды
    (`&amp;quot;`), поэтому декодирование повторяется до стабильного результата.
    """
    text = value
    for _ in range(_MAX_UNESCAPE_PASSES):
        decoded = html.unescape(text)
        if decoded == text:
            break
        text = decoded
    text = _TAG.sub(" ", text).replace("\xa0", " ")
    if keep_newlines:
        lines = (_SPACES.sub(" ", line).strip() for line in text.splitlines())
        return "\n".join(lines).strip()
    return " ".join(text.split())


def clean_optional_text(value: str | None, *, keep_newlines: bool = False) -> str | None:
    if value is None:
        return None
    return clean_text(value, keep_newlines=keep_newlines) or None
