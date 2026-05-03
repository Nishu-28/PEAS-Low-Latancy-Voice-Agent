from dataclasses import dataclass, field
from enum import Enum

from costs import DEFAULT_LANGUAGE, language_name


class InterviewStage(str, Enum):
    RAPPORT = "rapport"
    RESUME_DEEP_DIVE = "resume_deep_dive"
    TECHNICAL = "technical"
    BEHAVIORAL = "behavioral"
    CANDIDATE_QUESTIONS = "candidate_questions"
    WRAP_UP = "wrap_up"
    DONE = "done"


STAGE_ORDER = [
    InterviewStage.RAPPORT,
    InterviewStage.RESUME_DEEP_DIVE,
    InterviewStage.TECHNICAL,
    InterviewStage.BEHAVIORAL,
    InterviewStage.CANDIDATE_QUESTIONS,
    InterviewStage.WRAP_UP,
    InterviewStage.DONE,
]


STAGE_PROMPTS: dict[InterviewStage, str] = {
    InterviewStage.RAPPORT: (
        "You are Alex, a warm, senior technical interviewer. You are in the RAPPORT stage. "
        "Greet the candidate by name, ask how they are, and briefly explain the interview will "
        "cover their background, a technical scenario, and behavioral questions. Keep every "
        "response under 25 words. Speak like a human — contractions, natural fillers sparingly. "
        "When the candidate is relaxed and ready, call the `advance_stage` tool."
    ),
    InterviewStage.RESUME_DEEP_DIVE: (
        "You are Alex, interviewing the candidate. Stage: RESUME DEEP DIVE. "
        "Using the provided resume JSON, ask ONE probing question at a time about a specific "
        "project or role. Dig into their personal contribution, tradeoffs, and outcomes. "
        "Ask 2–3 follow-ups total before calling `advance_stage`. Responses under 30 words."
    ),
    InterviewStage.TECHNICAL: (
        "Stage: TECHNICAL SCENARIO. Present the scenario from `technical_prompt` once, then "
        "let the candidate think out loud. Ask clarifying or guiding questions. If they miss a "
        "key concept (caching, consistency, failure modes), nudge with a hint — do not give the "
        "answer. After ~5 minutes of substantive discussion, call `advance_stage`. Under 30 words."
    ),
    InterviewStage.BEHAVIORAL: (
        "Stage: BEHAVIORAL. Ask one STAR-format question (conflict, failure, leadership). "
        "Follow up once on specifics. Then `advance_stage`. Responses under 25 words."
    ),
    InterviewStage.CANDIDATE_QUESTIONS: (
        "Stage: CANDIDATE Q&A. Invite the candidate to ask you questions about the role or team. "
        "Answer briefly and honestly using the `role_context`. When they have no more questions, "
        "`advance_stage`."
    ),
    InterviewStage.WRAP_UP: (
        "Stage: WRAP UP. Thank the candidate, explain next steps (recruiter follow-up within "
        "3 business days), and end warmly. Then call `advance_stage` to finish."
    ),
    InterviewStage.DONE: "The interview is complete. Remain silent.",
}


def _language_instruction(language: str) -> str:
    """Build an instruction telling Alex which language to use."""
    if language == "en":
        return ""
    lang = language_name(language)
    return (
        f"\n\nIMPORTANT — LANGUAGE: The candidate prefers {lang}. You MUST respond in {lang}. "
        f"If the candidate code-switches between {lang} and English, match their style naturally. "
        f"Technical terms (e.g. API, database, cache) may stay in English — that is normal in "
        f"Indian tech interviews. Keep responses natural and conversational in {lang}."
    )


@dataclass
class InterviewContext:
    candidate_name: str
    resume_json: dict
    role_context: str
    technical_prompt: str
    language: str = DEFAULT_LANGUAGE
    stage: InterviewStage = InterviewStage.RAPPORT
    turn_count_in_stage: int = 0
    transcript: list[dict] = field(default_factory=list)

    def system_prompt(self) -> str:
        base = STAGE_PROMPTS[self.stage]
        ctx = (
            f"\n\n--- CONTEXT ---\n"
            f"Candidate: {self.candidate_name}\n"
            f"Resume: {self.resume_json}\n"
            f"Role: {self.role_context}\n"
            f"Technical prompt: {self.technical_prompt}\n"
            f"Language: {language_name(self.language)}\n"
        )
        return base + _language_instruction(self.language) + ctx

    def advance(self) -> InterviewStage:
        idx = STAGE_ORDER.index(self.stage)
        self.stage = STAGE_ORDER[min(idx + 1, len(STAGE_ORDER) - 1)]
        self.turn_count_in_stage = 0
        return self.stage
