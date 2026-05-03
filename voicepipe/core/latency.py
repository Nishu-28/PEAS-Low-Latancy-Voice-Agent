"""Latency tracking utilities."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from voicepipe.core.turn import LatencyBreakdown


class LatencyTimer:
    """Tracks timestamps across pipeline stages for one turn."""

    def __init__(self):
        self._marks: dict[str, float] = {}

    def mark(self, name: str) -> None:
        self._marks[name] = time.perf_counter()

    def elapsed_ms(self, start: str, end: str) -> float:
        s = self._marks.get(start)
        e = self._marks.get(end)
        if s is None or e is None:
            return 0.0
        return (e - s) * 1000

    def breakdown(self) -> LatencyBreakdown:
        return LatencyBreakdown(
            vad_ms=self.elapsed_ms("speech_end", "stt_final"),
            stt_final_ms=self.elapsed_ms("stt_final", "llm_start"),
            llm_ttft_ms=self.elapsed_ms("llm_start", "llm_first_token"),
            llm_full_ms=self.elapsed_ms("llm_start", "llm_done"),
            tts_ttfb_ms=self.elapsed_ms("tts_start", "tts_first_byte"),
            total_ms=self.elapsed_ms("speech_end", "tts_first_byte"),
        )


@dataclass
class LatencyStats:
    """Aggregated latency statistics across multiple turns."""
    samples: list[LatencyBreakdown] = field(default_factory=list)

    def add(self, breakdown: LatencyBreakdown) -> None:
        self.samples.append(breakdown)

    @property
    def count(self) -> int:
        return len(self.samples)

    @property
    def under_800_pct(self) -> float:
        if not self.samples:
            return 0.0
        under = sum(1 for s in self.samples if s.under_target)
        return (under / len(self.samples)) * 100

    def percentile(self, field_name: str, p: float) -> float:
        vals = sorted(getattr(s, field_name) for s in self.samples)
        if not vals:
            return 0.0
        idx = int(len(vals) * p / 100)
        return vals[min(idx, len(vals) - 1)]

    def summary(self) -> dict:
        if not self.samples:
            return {}
        return {
            "count": self.count,
            "total_p50_ms": round(self.percentile("total_ms", 50), 1),
            "total_p95_ms": round(self.percentile("total_ms", 95), 1),
            "llm_ttft_p50_ms": round(self.percentile("llm_ttft_ms", 50), 1),
            "tts_ttfb_p50_ms": round(self.percentile("tts_ttfb_ms", 50), 1),
            "under_800ms_pct": round(self.under_800_pct, 1),
        }
