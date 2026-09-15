from pydantic import BaseModel, ConfigDict


class ArtistShort(BaseModel):
    id: int
    name: str
    image_url: str | None = None
    genre: str | None = None

    model_config = ConfigDict(from_attributes=True)


class ArtistResponse(ArtistShort):
    description: str | None = None
    country: str | None = None
    instagram_url: str | None = None
    telegram_url: str | None = None
    vk_url: str | None = None

    model_config = ConfigDict(from_attributes=True)
