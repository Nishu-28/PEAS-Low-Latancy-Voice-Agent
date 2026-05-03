"""Post-interview summary generator. Callable from CLI or the API."""
import json
import os
import sys
from pathlib import Path

import anthropic

SUMMARY_PROMPT = """You are a hiring manager reviewing an AI-conducted interview.
You have per-answer rubric scores from an async grader.

The candidate may have responded in any language — Hindi, Tamil, Telugu, or
another Indian language. Evaluate substance regardless of language used.

Produce a strict JSON report with keys:
  overall_recommendation: "strong_hire" | "hire" | "lean_hire" | "no_hire" | "strong_no_hire"
  confidence: 0.0-1.0
  headline: one sentence
  strengths: string[]
  concerns: string[]
  per_stage: { rapport, resume_deep_dive, technical, behavioral }
  recommended_next_step: string
  interview_cost_usd: number (from the cost data if provided)

Be direct. Ground every claim in a specific moment. No hedging."""


def _client():
    return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def _parse(text: str) -> dict:
    try:
        return json.loads(text[text.find("{"): text.rfind("}") + 1])
    except Exception:
        return {"raw": text}


def generate_from_records(session_id: str, records: list[dict]) -> dict:
    msg = _client().messages.create(
        model="claude-opus-4-6",
        max_tokens=2000,
        system=SUMMARY_PROMPT,
        messages=[{
            "role": "user",
            "content": f"Session {session_id}\n\nEvaluator records:\n{json.dumps(records, indent=2, default=str)}",
        }],
    )
    return _parse(msg.content[0].text)


def generate_from_file(report_path: Path) -> dict:
    data = json.loads(report_path.read_text())
    result = generate_from_records(data["session_id"], data["records"])
    out = report_path.with_name(f"{report_path.stem}-summary.json")
    out.write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: python summary.py reports/<session-id>.json")
        sys.exit(1)
    print(json.dumps(generate_from_file(Path(sys.argv[1])), indent=2))
