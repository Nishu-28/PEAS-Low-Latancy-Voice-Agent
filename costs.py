"""Language mappings and cost tracking for the multilingual voice agent."""
from __future__ import annotations

from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# Supported languages — code mappings per provider
# ---------------------------------------------------------------------------

# Each language entry includes:
#   name          — display name
#   deepgram      — Deepgram Nova-3 language code
#   tts_provider  — "cartesia" (en/hi, ~150ms TTFB) or "sarvam" (all Indian, ~200-400ms TTFB)
#   cartesia_voice/model — Cartesia config (for en/hi)
#   sarvam_lang   — Sarvam AI BCP-47 code (for Indian languages)
#   sarvam_speaker— Sarvam Bulbul voice name
#   voice_name    — human-readable label for logs
SUPPORTED_LANGUAGES: dict[str, dict] = {
    "en": {
        "name": "English",
        "deepgram": "en",
        "tts_provider": "cartesia",
        "cartesia_voice": "a0e99841-438c-4a64-b679-ae501e7d6091",
        "cartesia_model": "sonic-2",
        "sarvam_lang": "en-IN",
        "sarvam_speaker": "shubh",
        "voice_name": "Cartesia Sonic-2",
    },
    "hi": {
        "name": "Hindi",
        "deepgram": "hi",
        "tts_provider": "cartesia",
        "cartesia_voice": "20e68f5c-08e5-42d0-8e9b-6e716fd1ae66",
        "cartesia_model": "sonic-multilingual",
        "sarvam_lang": "hi-IN",
        "sarvam_speaker": "shubh",
        "voice_name": "Cartesia Vivek",
    },
    "ta": {
        "name": "Tamil",
        "deepgram": "ta",
        "tts_provider": "sarvam",
        "cartesia_voice": None,
        "cartesia_model": None,
        "sarvam_lang": "ta-IN",
        "sarvam_speaker": "anushka",
        "voice_name": "Sarvam Anushka",
    },
    "te": {
        "name": "Telugu",
        "deepgram": "te",
        "tts_provider": "sarvam",
        "cartesia_voice": None,
        "cartesia_model": None,
        "sarvam_lang": "te-IN",
        "sarvam_speaker": "manisha",
        "voice_name": "Sarvam Manisha",
    },
    "kn": {
        "name": "Kannada",
        "deepgram": "kn",
        "tts_provider": "sarvam",
        "cartesia_voice": None,
        "cartesia_model": None,
        "sarvam_lang": "kn-IN",
        "sarvam_speaker": "vidya",
        "voice_name": "Sarvam Vidya",
    },
    "ml": {
        "name": "Malayalam",
        "deepgram": "ml",
        "tts_provider": "sarvam",
        "cartesia_voice": None,
        "cartesia_model": None,
        "sarvam_lang": "ml-IN",
        "sarvam_speaker": "arya",
        "voice_name": "Sarvam Arya",
    },
    "bn": {
        "name": "Bengali",
        "deepgram": "bn",
        "tts_provider": "sarvam",
        "cartesia_voice": None,
        "cartesia_model": None,
        "sarvam_lang": "bn-IN",
        "sarvam_speaker": "anushka",
        "voice_name": "Sarvam Anushka",
    },
    "gu": {
        "name": "Gujarati",
        "deepgram": "gu",
        "tts_provider": "sarvam",
        "cartesia_voice": None,
        "cartesia_model": None,
        "sarvam_lang": "gu-IN",
        "sarvam_speaker": "manisha",
        "voice_name": "Sarvam Manisha",
    },
    "mr": {
        "name": "Marathi",
        "deepgram": "mr",
        "tts_provider": "sarvam",
        "cartesia_voice": None,
        "cartesia_model": None,
        "sarvam_lang": "mr-IN",
        "sarvam_speaker": "vidya",
        "voice_name": "Sarvam Vidya",
    },
}

DEFAULT_LANGUAGE = "en"

# Sarvam AI TTS pricing: ~$0.00036 / 1k characters (INR 30 / 10k chars)
SARVAM_COST_PER_CHAR = 0.00036 / 1000


def language_name(code: str) -> str:
    return SUPPORTED_LANGUAGES.get(code, {}).get("name", code)


def deepgram_lang(code: str) -> str:
    return SUPPORTED_LANGUAGES.get(code, SUPPORTED_LANGUAGES["en"])["deepgram"]


def tts_provider(code: str) -> str:
    """Return 'cartesia' or 'sarvam' based on what's available for this language."""
    return SUPPORTED_LANGUAGES.get(code, SUPPORTED_LANGUAGES["en"])["tts_provider"]


def cartesia_lang(code: str) -> str:
    return code if code in SUPPORTED_LANGUAGES else "en"


def cartesia_voice(code: str) -> str:
    return SUPPORTED_LANGUAGES.get(code, SUPPORTED_LANGUAGES["en"])["cartesia_voice"]


def cartesia_model(code: str) -> str:
    return SUPPORTED_LANGUAGES.get(code, SUPPORTED_LANGUAGES["en"])["cartesia_model"]


def cartesia_voice_name(code: str) -> str:
    return SUPPORTED_LANGUAGES.get(code, SUPPORTED_LANGUAGES["en"])["voice_name"]


def sarvam_lang(code: str) -> str:
    return SUPPORTED_LANGUAGES.get(code, SUPPORTED_LANGUAGES["en"])["sarvam_lang"]


def sarvam_speaker(code: str) -> str:
    return SUPPORTED_LANGUAGES.get(code, SUPPORTED_LANGUAGES["en"])["sarvam_speaker"]


# ---------------------------------------------------------------------------
# Per-API pricing (USD) — used to estimate cost per interview
# ---------------------------------------------------------------------------

# Deepgram Nova-3: $0.0043 / minute (pay-as-you-go)
DEEPGRAM_COST_PER_MIN = 0.0043

# Groq Llama-3.1-70B: $0.59 / 1M input tokens, $0.79 / 1M output tokens
GROQ_INPUT_COST_PER_TOKEN = 0.59 / 1_000_000
GROQ_OUTPUT_COST_PER_TOKEN = 0.79 / 1_000_000

# Groq Llama-3.1-8B: $0.05 / 1M input tokens, $0.08 / 1M output tokens
GROQ_8B_INPUT_COST_PER_TOKEN = 0.05 / 1_000_000
GROQ_8B_OUTPUT_COST_PER_TOKEN = 0.08 / 1_000_000

# Cartesia Sonic-2: $0.085 / 1k characters
CARTESIA_COST_PER_CHAR = 0.085 / 1000

# Anthropic Claude Sonnet (evaluator): $3 / 1M input, $15 / 1M output
ANTHROPIC_SONNET_INPUT_PER_TOKEN = 3.0 / 1_000_000
ANTHROPIC_SONNET_OUTPUT_PER_TOKEN = 15.0 / 1_000_000

# Anthropic Claude Opus (summary): $15 / 1M input, $75 / 1M output
ANTHROPIC_OPUS_INPUT_PER_TOKEN = 15.0 / 1_000_000
ANTHROPIC_OPUS_OUTPUT_PER_TOKEN = 75.0 / 1_000_000


@dataclass
class TurnCost:
    """Cost breakdown for a single conversation turn."""
    turn_number: int = 0
    stage: str = ""
    stt_audio_sec: float = 0.0
    llm_input_tokens: int = 0
    llm_output_tokens: int = 0
    tts_characters: int = 0
    eval_input_tokens: int = 0
    eval_output_tokens: int = 0

    @property
    def stt_cost(self) -> float:
        return (self.stt_audio_sec / 60) * DEEPGRAM_COST_PER_MIN

    @property
    def llm_cost(self) -> float:
        return (
            self.llm_input_tokens * GROQ_INPUT_COST_PER_TOKEN
            + self.llm_output_tokens * GROQ_OUTPUT_COST_PER_TOKEN
        )

    @property
    def tts_cost(self) -> float:
        return self.tts_characters * CARTESIA_COST_PER_CHAR

    @property
    def eval_cost(self) -> float:
        return (
            self.eval_input_tokens * ANTHROPIC_SONNET_INPUT_PER_TOKEN
            + self.eval_output_tokens * ANTHROPIC_SONNET_OUTPUT_PER_TOKEN
        )

    @property
    def total(self) -> float:
        return self.stt_cost + self.llm_cost + self.tts_cost + self.eval_cost

    def to_dict(self) -> dict:
        return {
            "turn": self.turn_number,
            "stage": self.stage,
            "stt_cost": round(self.stt_cost, 6),
            "llm_cost": round(self.llm_cost, 6),
            "tts_cost": round(self.tts_cost, 6),
            "eval_cost": round(self.eval_cost, 6),
            "total": round(self.total, 6),
        }


@dataclass
class SessionCostTracker:
    """Accumulates per-turn costs for one interview session."""
    session_id: str = ""
    turns: list[TurnCost] = field(default_factory=list)

    def add(self, turn: TurnCost):
        self.turns.append(turn)

    @property
    def total_cost(self) -> float:
        return sum(t.total for t in self.turns)

    def summary(self) -> dict:
        return {
            "session_id": self.session_id,
            "total_turns": len(self.turns),
            "total_cost_usd": round(self.total_cost, 6),
            "breakdown": {
                "stt": round(sum(t.stt_cost for t in self.turns), 6),
                "llm": round(sum(t.llm_cost for t in self.turns), 6),
                "tts": round(sum(t.tts_cost for t in self.turns), 6),
                "eval": round(sum(t.eval_cost for t in self.turns), 6),
            },
            "per_turn": [t.to_dict() for t in self.turns],
        }
