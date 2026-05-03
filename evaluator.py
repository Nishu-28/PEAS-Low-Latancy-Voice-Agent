import asyncio
import json
import logging
import os
from dataclasses import dataclass

import anthropic

import db
from costs import (
    ANTHROPIC_SONNET_INPUT_PER_TOKEN,
    ANTHROPIC_SONNET_OUTPUT_PER_TOKEN,
    TurnCost,
)

log = logging.getLogger("evaluator")

RUBRIC = """
Grade the candidate's latest answer on a 1-10 scale across:
- communication_clarity
- technical_accuracy
- depth_of_reasoning
- ownership (did they speak to THEIR contribution vs the team's)

The candidate may respond in any language — Hindi, Tamil, Telugu, Kannada, or
another Indian language, possibly code-switching with English. Evaluate the
SUBSTANCE of their answer regardless of language. Do NOT penalise for using
a non-English language.

Return strict JSON: {"scores": {...}, "notes": "<=40 words", "red_flags": []}
"""


@dataclass
class EvalRecord:
    stage: str
    question: str
    answer: str
    result: dict
    input_tokens: int = 0
    output_tokens: int = 0


class AsyncEvaluator:
    """Background grader. Never blocks the voice loop."""

    def __init__(self, session_id: str):
        self.session_id = session_id
        self.queue: asyncio.Queue = asyncio.Queue()
        self.records: list[EvalRecord] = []
        self._client = anthropic.AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        self._task: asyncio.Task | None = None
        self.total_input_tokens: int = 0
        self.total_output_tokens: int = 0

    def start(self):
        self._task = asyncio.create_task(self._worker())

    async def stop(self):
        await self.queue.put(None)
        if self._task:
            await self._task

    def submit(self, stage: str, question: str, answer: str):
        self.queue.put_nowait((stage, question, answer))

    async def _worker(self):
        while True:
            item = await self.queue.get()
            if item is None:
                return
            stage, question, answer = item
            try:
                result, in_tok, out_tok = await self._grade(stage, question, answer)
                self.total_input_tokens += in_tok
                self.total_output_tokens += out_tok
                self.records.append(EvalRecord(stage, question, answer, result, in_tok, out_tok))
                await asyncio.to_thread(
                    db.insert_evaluation, self.session_id, stage, question, answer, result
                )
            except Exception as e:
                log.exception("evaluator failed: %s", e)

    async def _grade(self, stage: str, question: str, answer: str) -> tuple[dict, int, int]:
        msg = await self._client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=400,
            system=RUBRIC,
            messages=[{
                "role": "user",
                "content": f"Stage: {stage}\nQ: {question}\nA: {answer}",
            }],
        )
        in_tok = msg.usage.input_tokens
        out_tok = msg.usage.output_tokens
        text = msg.content[0].text
        try:
            parsed = json.loads(text[text.find("{"): text.rfind("}") + 1])
        except Exception:
            parsed = {"raw": text}
        return parsed, in_tok, out_tok

    def eval_cost_usd(self) -> float:
        return (
            self.total_input_tokens * ANTHROPIC_SONNET_INPUT_PER_TOKEN
            + self.total_output_tokens * ANTHROPIC_SONNET_OUTPUT_PER_TOKEN
        )

    def final_report(self) -> dict:
        return {
            "session_id": self.session_id,
            "record_count": len(self.records),
            "records": [r.__dict__ for r in self.records],
            "eval_cost_usd": round(self.eval_cost_usd(), 6),
            "eval_tokens": {
                "input": self.total_input_tokens,
                "output": self.total_output_tokens,
            },
        }
