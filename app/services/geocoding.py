import html
import logging
import re
from dataclasses import dataclass

import httpx

from app.core.config import settings


logger = logging.getLogger(__name__)


_HOUSE_NUMBER = (
    r"\d+(?:[A-Za-zА-Яа-яЁё]\d*[A-Za-zА-Яа-яЁё]?|"
    r"\s*[кКсС]\s*\d+[A-Za-zА-Яа-яЁё]?|"
    r"[/-]\d+[A-Za-zА-Яа-яЁё]?)?"
)
_STREET_TYPE = (
    r"улица|ул\.?|проспект|просп\.?|пр-т\.?|пр\.?|переулок|пер\.?|"
    r"площадь|пл\.?|набережная|наб\.?|бульвар|бул\.?|шоссе|ш\.?|"
    r"проезд|пр-д\.?|тупик|туп\.?|аллея|алл\.?|линия|лин\.?|"
    r"тракт|сквер"
)
_STREET_TYPE_RE = re.compile(
    rf"(?<!\w)(?:{_STREET_TYPE})(?=[\s,.;:]|\d|$)",
    re.IGNORECASE,
)
_ABBREVIATION_DOT_RE = re.compile(
    r"(?<!\w)(?:ул|просп|пр-т|пр|пер|пл|наб|бул|ш|пр-д|туп|алл|лин)"
    r"(?:\.(?=\S)|(?=\d))",
    re.IGNORECASE,
)
_EXPLICIT_HOUSE_RE = re.compile(
    rf"(?<!\w)(?:дом|д\.?)\s*(?P<number>{_HOUSE_NUMBER})(?!\w)",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(rf"(?<!\w)(?P<number>{_HOUSE_NUMBER})(?!\w)")
_HOUSE_AFTER_TYPE_RE = re.compile(
    rf"^[ ,.;:-]*(?:(?:дом|д\.?)\s*)?(?P<number>{_HOUSE_NUMBER})(?!\w)",
    re.IGNORECASE,
)
_BARE_STREET_HOUSE_RE = re.compile(
    rf"(?<!\w)(?P<name>[A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9 .'-]*?)"
    rf"\s*(?:,\s*|\s+)(?:дом|д\.?)?\s*"
    rf"(?P<number>{_HOUSE_NUMBER})(?=$|[\s,.;:(])",
    re.IGNORECASE,
)
# Сокращения и полные формы из _STREET_TYPE -> единое написание.
_STREET_TYPES = {
    "улица": "улица", "ул": "улица",
    "проспект": "проспект", "просп": "проспект", "пр-т": "проспект", "пр": "проспект",
    "переулок": "переулок", "пер": "переулок",
    "площадь": "площадь", "пл": "площадь",
    "набережная": "набережная", "наб": "набережная",
    "бульвар": "бульвар", "бул": "бульвар",
    "шоссе": "шоссе", "ш": "шоссе",
    "проезд": "проезд", "пр-д": "проезд",
    "тупик": "тупик", "туп": "тупик",
    "аллея": "аллея", "алл": "аллея",
    "линия": "линия", "лин": "линия",
    "тракт": "тракт", "сквер": "сквер",
}


@dataclass(frozen=True)
class StreetAddress:
    street_type: str | None
    name: str
    house: str

    @property
    def street(self) -> str:
        return f"{self.street_type} {self.name}" if self.street_type else self.name

    @property
    def query(self) -> str:
        """Строка для геокодера."""
        return f"{self.street}, {self.house}"

    @property
    def display(self) -> str:
        """Единый формат для клиента."""
        return f"{self.street}, д. {self.house}"


_ACCEPTED_ARCGIS_TYPES = {
    "PointAddress",
    "StreetAddress",
    "StreetAddressExt",
    "Subaddress",
}


def parse_street_address(address: str) -> StreetAddress | None:
    """Выделяет из адреса тип улицы, её название и номер дома.

    Например, ``г. Минск, пр-т Победителей, д. 20, офис 3`` даёт
    ``проспект``, ``Победителей`` и ``20``. Также поддерживается сокращённая запись
    ``Почаинская 17с``. Если название улицы или номер дома не найдены,
    адрес намеренно не отправляется в геокодер: поиск по одному названию
    площадки часто возвращает координаты другого объекта.
    """
    cleaned = " ".join(html.unescape(address).replace("|", ",").split())
    cleaned = _ABBREVIATION_DOT_RE.sub(
        lambda match: f"{match.group()} ",
        cleaned,
    )
    street_match = _STREET_TYPE_RE.search(cleaned)
    if street_match is None:
        # Timepad often omits the type of street: «Почаинская 17с».
        # Use the last comma-separated part so a leading city does not become
        # part of the street name.
        bare_matches = list(_BARE_STREET_HOUSE_RE.finditer(cleaned))
        if not bare_matches:
            return None
        bare_match = bare_matches[-1]
        # Тип улицы в источнике не указан, и мы его не выдумываем.
        return StreetAddress(None, bare_match.group("name").strip(), bare_match.group("number"))

    street_type = _STREET_TYPES[street_match.group().rstrip(".").lower()]

    tail = cleaned[street_match.end():].lstrip(" ,.;:-")
    house_after_type = _HOUSE_AFTER_TYPE_RE.match(tail)
    if house_after_type is not None:
        # Поддерживает обратную запись: «Тверская улица, дом 7».
        name = cleaned[:street_match.start()].rsplit(",", maxsplit=1)[-1]
        name = name.strip(" ,.;:-")
        if name:
            return StreetAddress(street_type, " ".join(name.split()), house_after_type.group("number"))

    house_match = _EXPLICIT_HOUSE_RE.search(tail)
    if house_match is not None:
        name = tail[:house_match.start()].strip(" ,.;:-")
        number = house_match.group("number")
    else:
        # При записи без «д.» берём номер из части до следующей запятой.
        # Это сохраняет название улицы вида «1-я Тверская» и не принимает
        # номер офиса после дома за номер самого дома.
        parts = re.split(r"[,;]", tail, maxsplit=2)
        number_match = None
        name = ""
        for index, part in enumerate(parts[:2]):
            matches = [
                match
                for match in _NUMBER_RE.finditer(part)
                if not part[match.end():].strip() or part[match.end():].strip()[0] in ".,;:-("
            ]
            if matches:
                number_match = matches[-1]
                previous = ", ".join(parts[:index])
                name = (
                    f"{previous}, {part[:number_match.start()]}"
                    if previous
                    else part[:number_match.start()]
                ).strip(" ,.;:-")
                break
        if number_match is None:
            return None
        number = number_match.group("number")

    name = " ".join(name.split()).strip(" ,.;:-")
    if not name:
        return None
    return StreetAddress(street_type, name, number)


class GeocodingService:
    async def search(self, query: str, limit: int = 5) -> list[dict]:
        cleaned = " ".join(query.split())
        if not cleaned:
            return []

        return await self._search_arcgis(cleaned, limit)

    @property
    def provider_name(self) -> str:
        return "arcgis"

    async def _search_arcgis(self, query: str, limit: int) -> list[dict]:
        params = {
            "SingleLine": query,
            "f": "json",
            "maxLocations": max(1, min(limit, 5)),
            "outFields": "*",
            "forStorage": "false",
        }
        timeout = httpx.Timeout(settings.geocoding_timeout_seconds)
        async with httpx.AsyncClient(
            timeout=timeout,
            headers={
                "User-Agent": "ConcertMap/1.0 (concert location search)",
                "Accept": "application/json",
            },
        ) as client:
            response = await client.get(settings.geocoding_url, params=params)
            response.raise_for_status()
            data = response.json()

        return self._parse_arcgis_response(data)

    @staticmethod
    def _parse_arcgis_response(data: object) -> list[dict]:
        """Преобразует точные адресные результаты ArcGIS в формат сервиса."""
        if not isinstance(data, dict):
            raise ValueError("ArcGIS geocoder returned invalid data")

        try:
            candidates = data["candidates"]
        except (KeyError, TypeError):
            raise ValueError("ArcGIS geocoder returned invalid data") from None
        if not isinstance(candidates, list):
            raise ValueError("ArcGIS geocoder returned invalid data")

        results = []
        for candidate in candidates:
            try:
                location = candidate["location"]
                longitude = float(location["x"])
                latitude = float(location["y"])
                score = float(candidate["score"])
                attributes = candidate.get("attributes") or {}
                address_type = attributes.get("Addr_type")
                display_name = str(candidate["address"]).strip()
            except (KeyError, TypeError, ValueError):
                continue

            if address_type not in _ACCEPTED_ARCGIS_TYPES or score < 85:
                continue
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                continue
            if not display_name:
                continue
            results.append({
                "name": str(attributes.get("ShortLabel") or display_name).strip(),
                "display_name": display_name,
                "latitude": latitude,
                "longitude": longitude,
                "score": score,
            })
        return results
