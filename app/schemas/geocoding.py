from pydantic import BaseModel, Field


class GeocodingResult(BaseModel):
    name: str
    display_name: str
    latitude: float
    longitude: float


class GeocodingSearchResponse(BaseModel):
    query: str
    results: list[GeocodingResult] = Field(default_factory=list)
