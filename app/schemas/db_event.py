from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EventResponse(BaseModel):
    id: int
    kudago_id: int
    artist_name: str | None
    title: str
    starts_at: datetime
    place_name: str | None
    city: str | None
    latitude: float | None
    longitude: float | None
    event_url: str | None

    model_config = ConfigDict(from_attributes=True)


EventListItem = EventResponse
EventMapItem = EventResponse
