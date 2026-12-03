"""Conservative Russian address normalization and geocoder result verification."""
from dataclasses import dataclass, field
from html import unescape
import re
from typing import Literal


@dataclass(frozen=True)
class ParsedAddress:
    query: str
    city: str
    street: str
    house: str
    complete: bool


@dataclass
class AddressMatch:
    status: Literal['matched', 'ambiguous', 'not_found']
    query: str
    latitude: float | None = None
    longitude: float | None = None
    candidates: list[dict] = field(default_factory=list)


def clean(value: str) -> str:
    value = re.sub(r'<[^>]*>', ' ', unescape(value))
    value = re.sub(r'^\s*адрес\s*:\s*', '', value, flags=re.I)
    return ' '.join(value.split()).strip(' ,;')


def canonical(value: str) -> str:
    value = clean(value).casefold().replace('ё', 'е')
    replacements = [
        (r'\bул\.(?=\s|$|,)', 'улица'),
        (r'\bпр-т\b', 'проспект'),
        (r'\bпер\.(?=\s|$|,)', 'переулок'),
        (r'\bнаб\.(?=\s|$|,)', 'набережная'),
    ]
    for pattern, replacement in replacements:
        value = re.sub(pattern, replacement, value)
    return value


def city_key(value: str) -> str:
    return re.sub(r'^(?:город\s+|г\.\s*)', '', canonical(value)).strip()


def street_key(value: str) -> str:
    # "улица" may be omitted; other road types must agree.
    return ' '.join(re.sub(r'\bулица\b', '', canonical(value)).strip(' ,').split())


def house_key(value: str) -> str:
    value = canonical(value)
    value = re.sub(r'\b(?:строение|стр\.?)(?=\s*\d)', 'с', value)
    value = re.sub(r'\b(?:корпус|корп\.?)(?=\s*\d)', 'к', value)
    return re.sub(r'\s+', '', value)


# Never discard a corpus/building suffix or infer a house from a venue name.
HOUSE = re.compile(
    r'^(?P<street>.+?)(?:,\s*|\s+(?:дом\s+|д\.\s*))'
    r'(?:(?:дом\s+|д\.\s*))?'
    r'(?P<house>\d+[а-яa-z]?(?:[/-]\d+[а-яa-z]?)?'
    r'(?:\s*,?\s*(?:строение|стр\.?|корпус|корп\.?|с|к)\s*\d+[а-яa-z]?){0,2})$',
    re.I,
)


def parse_address(place_name: str, city: str | None) -> ParsedAddress:
    value = canonical(place_name)
    city = clean(city or '')
    parts = [p.strip() for p in value.split(',') if p.strip()]
    parts = [p for p in parts if city_key(p) != city_key(city)]
    value = ', '.join(parts)
    match = HOUSE.fullmatch(value)
    if not match:
        return ParsedAddress(', '.join(filter(None, (value, city))), city, '', '', False)
    street = match['street'].split(',')[-1].strip()
    # A leftover number or service instruction in the street makes it unsafe.
    complete = bool(city and street and not re.search(r'\b(?:этаж|офис|зал|вход)\b', street))
    house = house_key(match['house'])
    return ParsedAddress(f'{street}, {house}, {city}'.strip(', '), city, street, house, complete)


def classify_address(parsed: ParsedAddress, candidates: list[dict]) -> AddressMatch:
    if not candidates:
        return AddressMatch('not_found', parsed.query)
    exact = []
    for candidate in candidates:
        address = candidate.get('address') or {}
        cities = [address.get(key, '') for key in ('city', 'town', 'village', 'municipality')]
        road = address.get('road') or address.get('pedestrian') or ''
        house = address.get('house_number') or ''
        if (parsed.complete and city_key(parsed.city) in [city_key(c) for c in cities if c]
                and street_key(parsed.street) == street_key(road)
                and house_key(parsed.house) == house_key(house)):
            exact.append(candidate)
    # Multiple objects at the same address may be different buildings/entrances.
    if len(exact) == 1:
        candidate = exact[0]
        lat, lon = candidate.get('latitude'), candidate.get('longitude')
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)) and -90 <= lat <= 90 and -180 <= lon <= 180:
            return AddressMatch('matched', parsed.query, lat, lon, candidates)
    return AddressMatch('ambiguous', parsed.query, candidates=candidates)
