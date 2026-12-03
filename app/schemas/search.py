from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class SearchItem(BaseModel):
    type: Literal["event", "news"]
    id: int
    title: str
    date: datetime | None
    event_id: int | None
    city: str | None
    artist_name: str | None
    place_name: str | None
    author_id: int | None
    url: str | None
    relevance: float


class SearchResponse(BaseModel):
    items: list[SearchItem]
    total: int
    limit: int
    offset: int
