import asyncio
import json
import os
import secrets
import uuid

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from livekit import api
from pydantic import BaseModel

import db
import summary as summary_mod
from costs import SUPPORTED_LANGUAGES, DEFAULT_LANGUAGE

load_dotenv()
db.init()

API_KEY = os.environ.get("INTERVIEW_API_KEY") or secrets.token_urlsafe(24)
print(f"[token_server] INTERVIEW_API_KEY={API_KEY}")

app = FastAPI(title="Interview Agent API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("ALLOWED_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


def require_api_key(x_api_key: str = Header(default="")):
    if not secrets.compare_digest(x_api_key, API_KEY):
        raise HTTPException(status_code=401, detail="invalid api key")


class StartRequest(BaseModel):
    candidate_name: str
    role_context: str | None = None
    technical_prompt: str | None = None
    resume: dict | None = None
    language: str | None = None


@app.post("/start-interview")
async def start_interview(req: StartRequest, _: None = Depends(require_api_key)):
    if not req.candidate_name.strip():
        raise HTTPException(400, "candidate_name required")

    lang = req.language or DEFAULT_LANGUAGE
    if lang not in SUPPORTED_LANGUAGES:
        raise HTTPException(400, f"unsupported language: {lang}. supported: {list(SUPPORTED_LANGUAGES.keys())}")

    session_id = str(uuid.uuid4())
    room_name = f"interview-{session_id[:8]}"
    identity = f"candidate-{session_id[:8]}"

    role = req.role_context or "Senior Backend Engineer"
    prompt = req.technical_prompt or "Design a URL shortener for 100k rps."
    resume = req.resume or {}

    metadata = json.dumps({
        "session_id": session_id,
        "name": req.candidate_name,
        "role_context": role,
        "technical_prompt": prompt,
        "resume": resume,
        "language": lang,
    })

    lkapi = api.LiveKitAPI(
        url=os.environ["LIVEKIT_URL"],
        api_key=os.environ["LIVEKIT_API_KEY"],
        api_secret=os.environ["LIVEKIT_API_SECRET"],
    )
    try:
        await lkapi.room.create_room(api.CreateRoomRequest(
            name=room_name,
            metadata=metadata,
            empty_timeout=300,
        ))
    finally:
        await lkapi.aclose()

    db.create_session(session_id, room_name, req.candidate_name, role, prompt, resume, language=lang)

    token = (
        api.AccessToken(os.environ["LIVEKIT_API_KEY"], os.environ["LIVEKIT_API_SECRET"])
        .with_identity(identity)
        .with_name(req.candidate_name)
        .with_grants(api.VideoGrants(
            room_join=True,
            room=room_name,
            can_publish=True,
            can_subscribe=True,
        ))
        .to_jwt()
    )

    return {
        "session_id": session_id,
        "token": token,
        "url": os.environ["LIVEKIT_URL"],
        "room": room_name,
    }


@app.get("/sessions")
def list_sessions(_: None = Depends(require_api_key)):
    return {"sessions": db.list_sessions()}


@app.get("/sessions/{session_id}")
def get_session(session_id: str, _: None = Depends(require_api_key)):
    s = db.get_session(session_id)
    if not s:
        raise HTTPException(404, "not found")
    s["evaluations"] = db.get_evaluations(session_id)
    return s


@app.post("/sessions/{session_id}/summarize")
async def summarize(session_id: str, _: None = Depends(require_api_key)):
    s = db.get_session(session_id)
    if not s:
        raise HTTPException(404, "not found")
    evals = db.get_evaluations(session_id)
    report = await asyncio.to_thread(summary_mod.generate_from_records, session_id, evals)
    db.save_summary(session_id, report)
    return report


@app.get("/sessions/{session_id}/costs")
def get_costs(session_id: str, _: None = Depends(require_api_key)):
    s = db.get_session(session_id)
    if not s:
        raise HTTPException(404, "not found")
    costs = db.get_session_costs(session_id)
    total = db.get_session_total_cost(session_id)
    return {"session_id": session_id, "total_cost_usd": total, "turns": costs}


@app.get("/languages")
def list_languages():
    return {"languages": {k: v["name"] for k, v in SUPPORTED_LANGUAGES.items()}}
