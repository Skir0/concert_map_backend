from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse


router = APIRouter(tags=["Support test page"])
PAGE = Path(__file__).resolve().parents[1] / "static" / "support-test.html"


@router.get("/support-test", include_in_schema=False)
async def support_test_page():
    return FileResponse(PAGE)
