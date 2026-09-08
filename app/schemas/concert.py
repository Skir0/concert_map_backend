from datetime import datetime
from pydantic import BaseModel
from typing import Optional


class Artist(BaseModel):
    id: Optional[int] = None
    name: str

    instagram_url: Optional[str] = None
    telegram_url: Optional[str] = None
    vk_url: Optional[str] = None


class Venue(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None

    latitude: Optional[float] = None
    longitude: Optional[float] = None


class Concert(BaseModel):
    id: int
    title: str

    description: Optional[str] = None

    artist: Optional[Artist] = None
    venue: Optional[Venue] = None

    start_datetime: Optional[datetime] = None

    price: Optional[str] = None

    ticket_url: Optional[str] = None
    event_url: Optional[str] = None

    image_url: Optional[str] = None

    age_restriction: Optional[str] = None