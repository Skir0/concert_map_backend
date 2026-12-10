from typing import Literal

from pydantic import BaseModel


SupportedLanguage = Literal["ru", "be", "en"]


class LanguagePreference(BaseModel):
    language: SupportedLanguage
