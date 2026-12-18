import pytest

from app.core.text import clean_optional_text, clean_text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Квартирник &quot;Ындустрии&quot;", 'Квартирник "Ындустрии"'),
        ("Rock &amp;amp; Roll", "Rock & Roll"),
        ("It&#39;s &laquo;live&raquo;", "It's «live»"),
        ("  много   пробелов\xa0тут ", "много пробелов тут"),
        ("<b>Жирный</b> заголовок", "Жирный заголовок"),
        ("&lt;script&gt;alert(1)&lt;/script&gt;Концерт", "alert(1) Концерт"),
        ("Группа <3 и 2 < 5", "Группа <3 и 2 < 5"),
        ("Обычный текст", "Обычный текст"),
    ],
)
def test_clean_text(raw, expected):
    assert clean_text(raw) == expected


def test_clean_text_can_keep_newlines():
    assert clean_text("a &amp; b\n\n  <p>c</p>", keep_newlines=True) == "a & b\n\nc"


def test_clean_optional_text_returns_none_for_empty():
    assert clean_optional_text(None) is None
    assert clean_optional_text(" <br> ") is None
