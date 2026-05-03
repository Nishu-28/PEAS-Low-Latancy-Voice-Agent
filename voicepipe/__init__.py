"""VoicePipe — Ultra-low-latency voice agent pipeline SDK."""

__version__ = "0.1.0"

from voicepipe.core.pipeline import (
    VoicePipeline,
    PipelineConfig,
    PipelineEvent,
    TranscriptEvent,
    AgentTextEvent,
    AgentAudioEvent,
    TurnCompleteEvent,
    ErrorEvent,
)
from voicepipe.core.turn import Turn, TurnCost, LatencyBreakdown
from voicepipe.core.cost import SessionCost
from voicepipe.core.latency import LatencyStats, LatencyTimer

from voicepipe.providers.stt.base import STTProvider, STTEvent, STTEventType
from voicepipe.providers.llm.base import LLMProvider, LLMChunk
from voicepipe.providers.tts.base import TTSProvider, TTSConfig

from voicepipe.language.router import LanguageRouter, LanguageConfig

__all__ = [
    # Pipeline
    "VoicePipeline",
    "PipelineConfig",
    # Events
    "PipelineEvent",
    "TranscriptEvent",
    "AgentTextEvent",
    "AgentAudioEvent",
    "TurnCompleteEvent",
    "ErrorEvent",
    # Data models
    "Turn",
    "TurnCost",
    "LatencyBreakdown",
    "SessionCost",
    "LatencyStats",
    "LatencyTimer",
    # Provider interfaces
    "STTProvider",
    "STTEvent",
    "STTEventType",
    "LLMProvider",
    "LLMChunk",
    "TTSProvider",
    "TTSConfig",
    # Language
    "LanguageRouter",
    "LanguageConfig",
]
