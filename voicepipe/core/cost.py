"""Cost metering for voice pipeline sessions."""
from __future__ import annotations

from dataclasses import dataclass, field

from voicepipe.core.turn import Turn, TurnCost


@dataclass
class SessionCost:
    """Accumulates cost across all turns in a session."""
    session_id: str = ""
    turns: list[Turn] = field(default_factory=list)

    def record(self, turn: Turn) -> None:
        self.turns.append(turn)

    @property
    def total_usd(self) -> float:
        return sum(t.cost.total for t in self.turns)

    @property
    def total_turns(self) -> int:
        return len(self.turns)

    def summary(self) -> dict:
        return {
            "session_id": self.session_id,
            "total_turns": self.total_turns,
            "total_cost_usd": round(self.total_usd, 6),
            "breakdown": {
                "stt_usd": round(sum(t.cost.stt for t in self.turns), 6),
                "llm_usd": round(sum(t.cost.llm for t in self.turns), 6),
                "tts_usd": round(sum(t.cost.tts for t in self.turns), 6),
            },
            "per_turn": [t.cost.to_dict() for t in self.turns],
        }

    def cost_per_minute(self) -> float:
        """Estimated cost per minute of conversation."""
        if not self.turns:
            return 0.0
        elapsed = self.turns[-1].timestamp - self.turns[0].timestamp
        if elapsed <= 0:
            return 0.0
        minutes = elapsed / 60
        return self.total_usd / minutes
