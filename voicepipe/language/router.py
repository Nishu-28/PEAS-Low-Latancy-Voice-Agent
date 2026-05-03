"""Language routing — maps language codes to optimal providers."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LanguageConfig:
    name: str
    code: str
    deepgram_code: str
    tts_provider: str  # "cartesia" or "sarvam"
    cartesia_voice: str | None = None
    cartesia_model: str | None = None
    sarvam_code: str | None = None
    sarvam_speaker: str | None = None
    voice_label: str = ""


# Built-in language registry
LANGUAGES: dict[str, LanguageConfig] = {
    "en": LanguageConfig(
        name="English", code="en", deepgram_code="en",
        tts_provider="cartesia",
        cartesia_voice="a0e99841-438c-4a64-b679-ae501e7d6091",
        cartesia_model="sonic-2",
        sarvam_code="en-IN", sarvam_speaker="shubh",
        voice_label="Cartesia Sonic-2",
    ),
    "hi": LanguageConfig(
        name="Hindi", code="hi", deepgram_code="hi",
        tts_provider="cartesia",
        cartesia_voice="20e68f5c-08e5-42d0-8e9b-6e716fd1ae66",
        cartesia_model="sonic-multilingual",
        sarvam_code="hi-IN", sarvam_speaker="shubh",
        voice_label="Cartesia Vivek",
    ),
    "ta": LanguageConfig(
        name="Tamil", code="ta", deepgram_code="ta",
        tts_provider="sarvam",
        sarvam_code="ta-IN", sarvam_speaker="anushka",
        voice_label="Sarvam Anushka",
    ),
    "te": LanguageConfig(
        name="Telugu", code="te", deepgram_code="te",
        tts_provider="sarvam",
        sarvam_code="te-IN", sarvam_speaker="manisha",
        voice_label="Sarvam Manisha",
    ),
    "kn": LanguageConfig(
        name="Kannada", code="kn", deepgram_code="kn",
        tts_provider="sarvam",
        sarvam_code="kn-IN", sarvam_speaker="vidya",
        voice_label="Sarvam Vidya",
    ),
    "ml": LanguageConfig(
        name="Malayalam", code="ml", deepgram_code="hi",
        tts_provider="sarvam",
        sarvam_code="ml-IN", sarvam_speaker="arya",
        voice_label="Sarvam Arya",
    ),
    "bn": LanguageConfig(
        name="Bengali", code="bn", deepgram_code="bn",
        tts_provider="sarvam",
        sarvam_code="bn-IN", sarvam_speaker="anushka",
        voice_label="Sarvam Anushka",
    ),
    "gu": LanguageConfig(
        name="Gujarati", code="gu", deepgram_code="gu",
        tts_provider="sarvam",
        sarvam_code="gu-IN", sarvam_speaker="manisha",
        voice_label="Sarvam Manisha",
    ),
    "mr": LanguageConfig(
        name="Marathi", code="mr", deepgram_code="mr",
        tts_provider="sarvam",
        sarvam_code="mr-IN", sarvam_speaker="vidya",
        voice_label="Sarvam Vidya",
    ),
}


class LanguageRouter:
    """Resolves language codes to provider-specific configurations."""

    def __init__(self, extra: dict[str, LanguageConfig] | None = None):
        self._langs = dict(LANGUAGES)
        if extra:
            self._langs.update(extra)

    @property
    def supported(self) -> dict[str, str]:
        return {k: v.name for k, v in self._langs.items()}

    def get(self, code: str) -> LanguageConfig:
        return self._langs.get(code, self._langs["en"])

    def tts_provider(self, code: str) -> str:
        return self.get(code).tts_provider

    def add(self, config: LanguageConfig) -> None:
        self._langs[config.code] = config
