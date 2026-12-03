import pytest

from app.services.geocoding import extract_street_address
from app.services.geocoding import GeocodingService


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("г. Минск, пр-т Победителей, д. 20, офис 3", "Победителей, 20"),
        ("Москва, ул. Тверская, 12", "Тверская, 12"),
        ("Шараповская ул.7\nSherwood Pub", "Шараповская, 7"),
        ("Столярный переулок 3к15", "Столярный, 3к15"),
        ("ул. Профсоюзная, 26 (цокольный этаж)", "Профсоюзная, 26"),
        ("Невский пр., д.70", "Невский, 70"),
        ("Улица Зодчего Росси, 2.", "Зодчего Росси, 2"),
        ("Большая Пушкарская д.50", "Большая Пушкарская, 50"),
        ("Почаинская 17с", "Почаинская, 17с"),
        ("Москва, Смоленская-Сенная 27", "Смоленская-Сенная, 27"),
        ("г. Минск, 1-я Тверская улица, дом 7А", "1-я Тверская, 7А"),
        ("пл. Свободы, 1", "Свободы, 1"),
        ("пер. Козлова, д. 5/1", "Козлова, 5/1"),
    ],
)
def test_extract_street_address(address, expected):
    assert extract_street_address(address) == expected


@pytest.mark.parametrize(
    "address",
    ["Минск, Дворец спорта", "Клуб Arena", "ул. Ленина"],
)
def test_extract_street_address_requires_street_and_house(address):
    assert extract_street_address(address) is None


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


