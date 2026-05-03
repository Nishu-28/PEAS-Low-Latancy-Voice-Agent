"""Turn data model — represents one complete user→agent exchange."""
from __future__ import annotations

from dataclasses import dataclass, field
import time


@dataclass
class LatencyBreakdown:
    """Per-stage latency in milliseconds."""
    vad_ms: float = 0.0
    stt_final_ms: float = 0.0
    llm_ttft_ms: float = 0.0
    llm_full_ms: float = 0.0
    tts_ttfb_ms: float = 0.0
    total_ms: float = 0.0

    @property
    def under_target(self) -> bool:
        return self.total_ms < 800

    def to_dict(self) -> dict:
        return {
            "vad_ms": round(self.vad_ms, 1),
            "stt_final_ms": round(self.stt_final_ms, 1),
            "llm_ttft_ms": round(self.llm_ttft_ms, 1),
            "llm_full_ms": round(self.llm_full_ms, 1),
            "tts_ttfb_ms": round(self.tts_ttfb_ms, 1),
            "total_ms": round(self.total_ms, 1),
            "under_800ms": self.under_target,
        }


@dataclass
class TurnCost:
    """Cost breakdown for a single turn in USD."""
    stt: float = 0.0
    llm: float = 0.0
    tts: float = 0.0

    @property
    def total(self) -> float:
        return self.stt + self.llm + self.tts

    def to_dict(self) -> dict:
        return {
            "stt_usd": round(self.stt, 6),
            "llm_usd": round(self.llm, 6),
            "tts_usd": round(self.tts, 6),
            "total_usd": round(self.total, 6),
        }


@dataclass
class Turn:
    """A complete conversational turn."""
    number: int = 0
    user_text: str = ""
    agent_text: str = ""
    language: str = "en"
    latency: LatencyBreakdown = field(default_factory=LatencyBreakdown)
    cost: TurnCost = field(default_factory=TurnCost)
    llm_usage: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)
    interrupted: bool = False

    def to_dict(self) -> dict:
        return {
            "turn": self.number,
            "user_text": self.user_text,
            "agent_text": self.agent_text,
            "language": self.language,
            "latency": self.latency.to_dict(),
            "cost": self.cost.to_dict(),
            "llm_usage": self.llm_usage,
            "interrupted": self.interrupted,
            "timestamp": self.timestamp,
        }
