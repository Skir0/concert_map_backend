from pydantic import BaseModel, ConfigDict


class ArtistShort(BaseModel):
    id: int
    name: str

    model_config = ConfigDict(from_attributes=True)


class ArtistResponse(ArtistShort):
    instagram_url: str | None = None
    telegram_url: str | None = None

    model_config = ConfigDict(from_attributes=True)
