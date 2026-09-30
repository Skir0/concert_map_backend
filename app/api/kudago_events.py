from fastapi import APIRouter, HTTPException, Query
import httpx

from app.services.kudago import KudaGoService


router = APIRouter(
    prefix="/api/kudago/events",
    tags=["KudaGo Events"],
)

kudago_service = KudaGoService()


@router.get("/")
async def get_events(
    city: str | None = Query(
        default=None,
        description="Код города KudaGo, например msk",
    ),
    page: int = Query(
        default=1,
        ge=1,
    ),
    page_size: int = Query(
        default=20,
        ge=1,
        le=100,
    ),
):
    """Проксирует запрос страницы событий в KudaGo."""
    try:
        return await kudago_service.get_events(
            city=city,
            page=page,
            page_size=page_size,
        )
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=exc.response.status_code,
            detail="KudaGo API returned an error",
        ) from exc
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="KudaGo API is unavailable",
        ) from exc


@router.get("/{event_id}")
async def get_event(
    event_id: int,
):
    """Проксирует запрос одного события в KudaGo."""
    try:
        return await kudago_service.get_event(
            event_id
        )

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="Event not found",
            ) from exc

        raise HTTPException(
            status_code=exc.response.status_code,
            detail="KudaGo API returned an error",
        ) from exc
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail="KudaGo API is unavailable",
        ) from exc
