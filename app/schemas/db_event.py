from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.artist import ArtistShort
from app.schemas.venue import VenueResponse


class EventListItem(BaseModel):
    id: int
    title: str
    start_datetime: datetime
    image_url: str | None = None

    artist: ArtistShort
    venue: VenueResponse

    model_config = ConfigDict(from_attributes=True)


class EventResponse(EventListItem):
    description: str | None = None
    end_datetime: datetime | None = None
    status: str
    source: str | None = None
    event_url: str | None = None
    price: str | None = None
    age_restriction: str | None = None


class EventMapItem(BaseModel):
    id: int
    title: str
    start_datetime: datetime

    artist: ArtistShort

    latitude: float
    longitude: float

    model_config = ConfigDict(from_attributes=True)
