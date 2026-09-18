from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.artist import ArtistShort


class EventListItem(BaseModel):
    id: int
    title: str
    starts_at: datetime
    place_name: str
    latitude: float
    longitude: float
    artist: ArtistShort
    event_url: str

    model_config = ConfigDict(from_attributes=True)


class EventResponse(EventListItem):
    kudago_id: int


class EventMapItem(BaseModel):
    id: int
    title: str
    starts_at: datetime

    artist: ArtistShort

    latitude: float
    longitude: float

    model_config = ConfigDict(from_attributes=True)
