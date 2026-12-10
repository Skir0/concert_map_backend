from fastapi import APIRouter, Request, Response

from app.schemas.language_preference import LanguagePreference
from app.services.language_preference import LanguagePreferenceService

router = APIRouter(
    prefix="/api/preferences/language",
    tags=["Preferences"],
)
language_preference_service = LanguagePreferenceService()


@router.get("")
async def get_language_preference(request: Request) -> dict[str, str]:
    return {
        "language": language_preference_service.get_language(request),
    }


@router.put("")
async def set_language_preference(
    preference: LanguagePreference,
    response: Response,
) -> dict[str, str]:
    language_preference_service.set_language(response, preference.language)
    return {"language": preference.language}
