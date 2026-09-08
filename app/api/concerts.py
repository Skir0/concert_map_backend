from fastapi import APIRouter, HTTPException, Query

from app.services.kudago import KudaGoService


router = APIRouter(
    prefix="/api/concerts",
    tags=["Concerts"],
)

kudago_service = KudaGoService()


@router.get("/")
async def get_concerts(
    city: str | None = Query(
        default=None,
        description="Код города KudaGo, например msk"
    ),
    page: int = 1,
    page_size: int = 20,
):
    return await kudago_service.get_events(
        city=city,
        page=page,
        page_size=page_size,
    )

@router.get("/{event_id}")
async def get_concert(event_id: int):
    return await kudago_service.get_event(event_id)

@router.get("/{event_id}")
async def get_concert(event_id: int):

    try:
        return await kudago_service.get_event(event_id)

    except Exception:
        raise HTTPException(
            status_code=404,
            detail="Concert not found",
        )