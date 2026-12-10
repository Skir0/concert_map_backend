from fastapi import Request, Response

from app.core.config import settings
from app.schemas.language_preference import SupportedLanguage

LANGUAGE_COOKIE_NAME = "lang"
LANGUAGE_COOKIE_MAX_AGE_SECONDS = 60 * 60 * 24 * 365
DEFAULT_LANGUAGE: SupportedLanguage = "ru"
SUPPORTED_LANGUAGES = frozenset({"ru", "be", "en"})


class LanguagePreferenceService:
    def get_language(self, request: Request) -> SupportedLanguage:
        value = request.cookies.get(LANGUAGE_COOKIE_NAME)
        if value in SUPPORTED_LANGUAGES:
            return value
        return DEFAULT_LANGUAGE

    def set_language(
        self,
        response: Response,
        language: SupportedLanguage,
    ) -> None:
        if language not in SUPPORTED_LANGUAGES:
            raise ValueError("Unsupported language")
        response.set_cookie(
            key=LANGUAGE_COOKIE_NAME,
            value=language,
            max_age=LANGUAGE_COOKIE_MAX_AGE_SECONDS,
            httponly=True,
            secure=settings.base_url.lower().startswith("https://"),
            samesite="lax",
            path="/",
        )
