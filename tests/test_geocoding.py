import pytest

from app.services.geocoding import parse_street_address
from app.services.geocoding import GeocodingService


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("г. Минск, пр-т Победителей, д. 20, офис 3", "проспект Победителей, д. 20"),
        ("Москва, ул. Тверская, 12", "улица Тверская, д. 12"),
        ("Шараповская ул.7\nSherwood Pub", "улица Шараповская, д. 7"),
        ("Столярный переулок 3к15", "переулок Столярный, д. 3к15"),
        ("ул. Профсоюзная, 26 (цокольный этаж)", "улица Профсоюзная, д. 26"),
        ("Невский пр., д.70", "проспект Невский, д. 70"),
        ("Улица Зодчего Росси, 2.", "улица Зодчего Росси, д. 2"),
        ("Большая Пушкарская д.50", "Большая Пушкарская, д. 50"),
        ("Почаинская 17с", "Почаинская, д. 17с"),
        ("Москва, Смоленская-Сенная 27", "Смоленская-Сенная, д. 27"),
        ("г. Минск, 1-я Тверская улица, дом 7А", "улица 1-я Тверская, д. 7А"),
        ("пл. Свободы, 1", "площадь Свободы, д. 1"),
        ("пер. Козлова, д. 5/1", "переулок Козлова, д. 5/1"),
    ],
)
def test_parse_street_address(address, expected):
    result = parse_street_address(address)
    assert result.display == expected
    # Повторный разбор готовой строки ничего не меняет.
    assert parse_street_address(result.display).display == expected


@pytest.mark.parametrize(
    "address",
    ["Минск, Дворец спорта", "Клуб Arena", "ул. Ленина"],
)
def test_parse_street_address_requires_street_and_house(address):
    assert parse_street_address(address) is None


def test_parse_arcgis_response_accepts_precise_house_result():
    response = {
        "candidates": [
            {
                "address": "Тверская улица, 12, Москва",
                "location": {"x": 37.6065726, "y": 55.7641070},
                "score": 97.11,
                "attributes": {
                    "Addr_type": "StreetAddress",
                    "ShortLabel": "Тверская улица, 12",
                },
            },
            {
                "address": "Тверская улица, Москва",
                "location": {"x": 37.60, "y": 55.76},
                "score": 90,
                "attributes": {"Addr_type": "StreetAddress"},
            },
        ]
    }

    results = GeocodingService._parse_arcgis_response(response)
    assert results[0]["latitude"] == 55.7641070
    assert results[0]["longitude"] == 37.6065726
    assert results[0]["score"] == 97.11


