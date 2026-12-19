"""Avatar upload is authenticated before reading or parsing the request body."""
from collections import OrderedDict
from pathlib import Path
from time import monotonic
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import UploadFile

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.models.user import User
from app.schemas.user import UserResponse
from app.services.avatars import MAX_FILE_BYTES, replace_avatar

router = APIRouter(tags=["Users"])
# Local to each worker; bounded memory, no additional infrastructure.
_attempts: OrderedDict[int, tuple[float, int]] = OrderedDict()


def check_avatar_request(request: Request, x_requested_with: str = Header(...)):
    if x_requested_with != "avatar":
        raise HTTPException(403, "X-Requested-With must be avatar")
    origin = request.headers.get("origin")
    allowed = {settings.base_url.rstrip("/"), *settings.cors_allowed_origins}
    if origin is not None and origin not in allowed:
        raise HTTPException(403, "Origin is not allowed")


def rate_limit(user_id: int):
    now = monotonic()
    while _attempts and now - next(iter(_attempts.values()))[0] >= 60:
        _attempts.popitem(last=False)
    start, count = _attempts.get(user_id, (now, 0))
    if count >= 10 or (user_id not in _attempts and len(_attempts) >= 4096):
        raise HTTPException(429, "Too many avatar changes", headers={"Retry-After": "60"})
    _attempts[user_id] = (start, count + 1)


@router.put(
    "/api/users/me/avatar", response_model=UserResponse,
    dependencies=[Depends(check_avatar_request)],
    openapi_extra={"requestBody": {"required": True, "content": {"multipart/form-data": {
        "schema": {"type": "object", "required": ["file"], "properties": {"file": {"type": "string", "format": "binary"}}}
    }}}},
)
async def upload_avatar(request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rate_limit(user.id)
    # Bound the entire body before invoking the multipart parser, including
    # chunked uploads and clients that lie about Content-Length.
    limit = MAX_FILE_BYTES + 64 * 1024
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(413, "Avatar request is too large")
        body.extend(chunk)

    async def receive():
        return {"type": "http.request", "body": bytes(body), "more_body": False}

    bounded_request = Request(request.scope, receive)
    async with bounded_request.form(max_files=1, max_fields=0) as form:
        upload = form.get("file")
        if len(form) != 1 or not isinstance(upload, UploadFile):
            raise HTTPException(422, "Provide one image in the file field")
        data = await upload.read(MAX_FILE_BYTES + 1)
    return await replace_avatar(db, user.id, data)


@router.delete("/api/users/me/avatar", status_code=204, dependencies=[Depends(check_avatar_request)])
async def delete_avatar(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rate_limit(user.id)
    await replace_avatar(db, user.id, None)
    return Response(status_code=204)


@router.get("/media/avatars/{key}", include_in_schema=False)
def get_avatar(key: str):
    try:
        if key != f"{UUID(key.removesuffix('.webp')).hex}.webp":
            raise ValueError
    except ValueError:
        raise HTTPException(404, "Avatar not found") from None
    path = Path(settings.avatar_storage_dir) / key
    if not path.is_file():
        raise HTTPException(404, "Avatar not found")
    return FileResponse(path, media_type="image/webp", headers={
        "Cache-Control": "public, max-age=86400, immutable",
        "X-Content-Type-Options": "nosniff",
    })
