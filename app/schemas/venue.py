from pydantic import BaseModel, ConfigDict


class VenueResponse(BaseModel):
    id: int
    name: str
    city: str
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None

    model_config = ConfigDict(from_attributes=True)
