# System Architecture — Sub-800ms Real-Time AI Interviewer

> Multilingual, streaming voice agent with async evaluation and cost tracking.
> Version: 2.0 (with Indian language support)

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [High-Level Architecture](#2-high-level-architecture)
3. [Deployment Modes](#3-deployment-modes)
4. [Streaming Voice Pipeline — Detailed](#4-streaming-voice-pipeline--detailed)
5. [Component Deep Dive](#5-component-deep-dive)
6. [Data Flow Diagrams](#6-data-flow-diagrams)
7. [State Machine — Interview FSM](#7-state-machine--interview-fsm)
8. [Database Schema](#8-database-schema)
9. [API Surface](#9-api-surface)
10. [Multilingual Architecture](#10-multilingual-architecture)
11. [Cost Tracking System](#11-cost-tracking-system)
12. [Latency Budget & Measurement](#12-latency-budget--measurement)
13. [Concurrency Model](#13-concurrency-model)
14. [External Service Dependencies](#14-external-service-dependencies)
15. [Security Model](#15-security-model)
16. [File-by-File Reference](#16-file-by-file-reference)
17. [Failure Modes & Resilience](#17-failure-modes--resilience)
18. [Known Limitations](#18-known-limitations)
19. [Extension Points](#19-extension-points)

---

## 1. System Overview

This system is a **real-time AI interviewer** ("Alex") that conducts structured
technical interviews via voice. The core engineering challenge is achieving
**sub-800ms end-to-end latency** (from the moment a candidate stops speaking to
the moment they hear Alex's first word), which is the threshold for natural
human-like dialogue.

### Core Principles

1. **Never sequentialize what can stream.** Every pipeline stage starts when the
   previous one has its *first usable byte*, not when it finishes.
2. **Decouple latency-critical from latency-tolerant.** The voice loop (STT →
   LLM → TTS) is the hot path. Evaluation, persistence, and recording run on
   separate async tasks and never block the hot path.
3. **Swap system prompts, not models.** The interview progresses through stages
   by swapping the system prompt, keeping the LLM context window small and
   generation fast.

### What It Does

- Conducts a 6-stage structured interview (rapport → resume → technical →
  behavioral → Q&A → wrap-up)
- Speaks and listens in 9 languages (English + 8 Indian languages)
- Grades each candidate answer in real-time on a rubric (async, never blocks
  the voice)
- Produces a post-interview hire/no-hire recommendation
- Tracks per-turn cost across all API providers
- Records sessions to S3 (optional)

---

## 2. High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              CLIENT TIER                                    │
│                                                                             │
│   ┌──────────────┐         ┌──────────────┐         ┌──────────────┐       │
│   │  Next.js Web │         │  Terminal     │         │  Benchmark   │       │
│   │  (page.tsx)  │         │  (live_demo)  │         │  (headless)  │       │
│   │  Browser+Mic │         │  Mic+Speaker  │         │  No audio    │       │
│   └──────┬───────┘         └──────┬───────┘         └──────┬───────┘       │
│          │ WebRTC                  │ WebSocket+PCM          │ HTTP          │
└──────────┼─────────────────────────┼─────────────────────────┼──────────────┘
           │                         │                         │
┌──────────┼─────────────────────────┼─────────────────────────┼──────────────┐
│          │           ORCHESTRATION TIER                       │              │
│          ▼                         ▼                         ▼              │
│   ┌──────────────┐         ┌──────────────┐         ┌──────────────┐       │
│   │ Token Server │         │  LiveAgent   │         │  Benchmark   │       │
│   │  (FastAPI)   │         │  (asyncio)   │         │  (asyncio)   │       │
│   │ token_server │         │  live_demo   │         │  benchmark   │       │
│   └──────┬───────┘         └──────┬───────┘         └──────────────┘       │
│          │                         │                                        │
│   ┌──────┴───────┐         ┌──────┴────────────────────────────┐           │
│   │ LiveKit Agent│         │        Voice Pipeline              │           │
│   │  (agent.py)  │◄────────┤  STT ──▶ LLM ──▶ TTS             │           │
│   │  WebRTC room │         │  (hot path, <800ms)               │           │
│   └──────┬───────┘         └───────────────────────────────────┘           │
│          │                                                                  │
│   ┌──────┴───────────────────────────────────────────────────┐             │
│   │                  SUPPORT SYSTEMS (async)                  │             │
│   │  ┌───────────┐  ┌───────────┐  ┌───────┐  ┌───────────┐ │             │
│   │  │ Evaluator │  │ State     │  │ Cost  │  │ Recording │ │             │
│   │  │ (Claude)  │  │ Machine   │  │Tracker│  │ (Egress)  │ │             │
│   │  └─────┬─────┘  └───────────┘  └───┬───┘  └───────────┘ │             │
│   │        │                            │                     │             │
│   │        ▼                            ▼                     │             │
│   │  ┌─────────────────────────────────────┐                 │             │
│   │  │          SQLite (db.py)             │                 │             │
│   │  │  sessions │ evaluations │ costs     │                 │             │
│   │  └─────────────────────────────────────┘                 │             │
│   └──────────────────────────────────────────────────────────┘             │
└─────────────────────────────────────────────────────────────────────────────┘
           │                    │                     │
           ▼                    ▼                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         EXTERNAL API TIER                                   │
│                                                                             │
│   ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐   │
│   │ Deepgram │  │   Groq   │  │ Cartesia │  │Anthropic │  │ LiveKit  │   │
│   │ Nova-3   │  │  LPU     │  │ Sonic-2  │  │ Claude   │  │  Cloud   │   │
│   │   STT    │  │ Llama-3  │  │   TTS    │  │ Eval+Sum │  │  WebRTC  │   │
│   │WebSocket │  │   HTTP   │  │   HTTP   │  │   HTTP   │  │WebSocket │   │
│   └──────────┘  └──────────┘  └──────────┘  └──────────┘  └──────────┘   │
│                                                                             │
│   ┌──────────┐                                                             │
│   │   S3     │  (optional — session recording storage)                     │
│   └──────────┘                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Deployment Modes

The system supports three distinct execution modes, each with different
trade-offs:

### Mode A: Full WebRTC (Production)

```
Browser ←WebRTC→ LiveKit Cloud ←→ agent.py ←→ {Deepgram, Groq, Cartesia}
                                      │
                               token_server.py (FastAPI)
```

- **Runs:** `agent.py dev` + `uvicorn token_server:app` + `cd web && npm run dev`
- **Transport:** WebRTC via LiveKit (sub-100ms transport latency)
- **Features:** Full FSM, barge-in, async evaluation, recording, cost tracking
- **Use case:** Actual interview sessions in a browser

### Mode B: Terminal Demo (Latency Proof)

```
Mic → sounddevice → Deepgram WS → Groq HTTP → Cartesia HTTP → sounddevice → Speaker
```

- **Runs:** `py live_demo.py [--language hi]`
- **Transport:** Direct WebSocket (Deepgram) + HTTP streaming (Groq, Cartesia)
- **Features:** Single system prompt (no FSM), latency table per turn, cost
  summary on exit
- **Use case:** Proving the sub-800ms claim with measurable numbers

### Mode C: Headless Benchmark

```
(no audio) → Groq HTTP → Cartesia HTTP → (discard audio)
```

- **Runs:** `py benchmark.py -n 25 --language hi`
- **Transport:** HTTP only (no mic, no speaker, no Deepgram)
- **Features:** Statistical distribution (mean/p50/p95/min/max), projected
  end-to-end with fixed overhead, cost estimate
- **Use case:** Quantitative proof without hardware dependencies

---

## 4. Streaming Voice Pipeline — Detailed

This is the latency-critical hot path. Every millisecond matters here.

### Turn Lifecycle

```
Time ──────────────────────────────────────────────────────────────────────▶

CANDIDATE      │▓▓▓▓▓ speaking ▓▓▓▓▓│ silence │
               │                     │         │
DEEPGRAM       │░░ streaming STT ░░░░│►speech_ │
(persistent    │ interim results     │  final  │
 WebSocket)    │ flowing             │  event  │
               │                     │    │    │
                                          │ t=0 (speech-end, clock starts)
                                          │
GROQ           ┊                          │►stream(messages)──────────────│
(HTTP stream)  ┊                          │  TTFT  │ tokens flowing ▓▓▓▓▓│
               ┊                          │~170ms  │      ~150ms         │
               ┊                          │        │                     │
CARTESIA       ┊                          ┊        ┊                     │►stream(text)──────────│
(HTTP stream)  ┊                          ┊        ┊                     │  TTFB  │ PCM bytes ▓▓│
               ┊                          ┊        ┊                     │~240ms  │             │
               ┊                          ┊        ┊                     │        │             │
SPEAKER        ┊                          ┊        ┊                     ┊        │►write(PCM)  │
(PortAudio)    ┊                          ┊        ┊                     ┊        │ playing ▓▓▓▓│
               ┊                          ┊        ┊                     ┊        │             │
               ┊                          ┊        ┊                     ┊        │             │
                                          │◄──────── total ≈ 510ms ──────────────►│
                                          t=0                         t=first-audio
```

### Critical Implementation Details

1. **Persistent Deepgram WebSocket.** One WebSocket per session, not per turn.
   Eliminates ~200ms TLS handshake per turn. Silence bytes sent during mute to
   keep the socket alive.

2. **`armed` guard for stale messages.** After TTS playback ends and the mic
   unmutes, Deepgram may still have buffered `speech_final` events from before.
   The `armed` flag ensures we only react to events that follow new speech in
   the current turn.

3. **Full LLM drain before TTS.** Groq's LPU generates ~800 tokens/sec, so the
   full response (~20 words, ~80ms after TTFT) finishes faster than chunking
   overhead. Sending the complete text to TTS in one shot eliminates audible
   pauses between sentence chunks.

4. **`asyncio.to_thread` for PortAudio writes.** PortAudio's `write()` blocks
   when Cartesia delivers faster than realtime (2-5x). Without the thread
   wrapper, this blocks the asyncio event loop and stalls the HTTP read, causing
   audio underruns.

5. **Latency measurement point.** The clock starts at `speech_final` and stops
   at the first `aiter_bytes()` yield from Cartesia. This is the *perceived*
   latency — the gap the candidate actually experiences.

---

## 5. Component Deep Dive

### 5.1 `state_machine.py` — Interview FSM

```
 RAPPORT ──▶ RESUME_DEEP_DIVE ──▶ TECHNICAL ──▶ BEHAVIORAL ──▶ CANDIDATE_QUESTIONS ──▶ WRAP_UP ──▶ DONE
   │              │                    │              │                │                    │
   │  2-3 turns   │   2-3 turns        │  ~5 min       │  1-2 turns     │  open-ended        │  1 turn
   │  ≤25 words   │   ≤30 words        │  ≤30 words    │  ≤25 words     │  varies            │  ≤30 words
   │              │                    │              │                │                    │
   └── advance_stage() tool call ──────┴──────────────┴────────────────┴────────────────────┘
```

**Key design:**
- Each stage has a dedicated system prompt. When the LLM calls `advance_stage`,
  the entire `chat_ctx.messages` is cleared and replaced with the new stage's
  system prompt. This keeps the context window small (~200 tokens system + last
  few turns) which directly reduces LLM TTFT.
- The LLM decides when to advance — it's a tool call, not a timer. The prompts
  guide it ("after 2-3 follow-ups", "after ~5 minutes of discussion").
- Language instructions are injected into every stage prompt via
  `_language_instruction()` when the interview is non-English.

**InterviewContext dataclass:**
```
InterviewContext
  ├── candidate_name: str
  ├── resume_json: dict
  ├── role_context: str
  ├── technical_prompt: str
  ├── language: str                    # "en", "hi", "ta", etc.
  ├── stage: InterviewStage            # current FSM state
  ├── turn_count_in_stage: int         # resets on advance
  └── transcript: list[dict]           # full conversation log
```

### 5.2 `agent.py` — LiveKit Voice Pipeline Agent

This is the production entrypoint. It wires together LiveKit's
`VoicePipelineAgent` with the project's interview logic.

**Initialization flow:**
```
entrypoint(job)
  │
  ├── job.connect(AUDIO_ONLY)
  ├── wait_for_participant()
  ├── load_candidate(job)              # reads room metadata or demo_candidate.json
  │     └── InterviewContext(language=meta["language"])
  ├── db.init() + db.create_session()
  ├── start_room_recording()           # optional S3 egress
  ├── AsyncEvaluator(session_id).start()
  │
  ├── VoicePipelineAgent(
  │     vad=silero.VAD(min_silence=0.2s),
  │     stt=deepgram.STT(nova-3, language=lang),
  │     llm=groq(llama-3.3-70b, temp=0.7),
  │     tts=cartesia.TTS(sonic-2, language=lang),
  │     turn_detector=EOUModel(),
  │     allow_interruptions=True,
  │     interrupt_speech_duration=0.4s,
  │     interrupt_min_words=2
  │   )
  │
  ├── event: agent_speech_committed → store last question
  ├── event: user_speech_committed  → log + submit to evaluator
  │
  ├── agent.say(greeting)              # language-aware greeting
  └── await shutdown
        ├── evaluator.stop()
        ├── stop_recording()
        ├── mark_session_ended()
        └── write report JSON
```

**Tool functions exposed to the LLM:**
- `advance_stage()` — clears chat context, loads next stage's system prompt
- `flag_concern(reason)` — submits a red flag to the evaluator queue

### 5.3 `live_demo.py` — Terminal Demo

A self-contained voice loop that doesn't require LiveKit. Designed to prove
latency claims with measurable per-turn breakdowns.

**Class: `LiveAgent`**
```
LiveAgent
  ├── language: str                    # from --language flag
  ├── loop: asyncio event loop
  ├── mic_q: Queue[bytes]              # audio chunks from mic callback
  ├── groq: AsyncGroq client
  ├── http: httpx.AsyncClient          # for Cartesia
  ├── history: list[dict]              # LLM conversation history
  ├── muted: bool                      # suppress mic during TTS
  ├── out: sd.RawOutputStream          # persistent speaker output
  ├── dg_ws: WebSocket                 # persistent Deepgram connection
  ├── dg_url: str                      # language-specific Deepgram URL
  ├── cost_tracker: SessionCostTracker
  └── turn_number: int
```

**Audio flow:**
```
sounddevice.RawInputStream (16kHz, int16)
  │ callback: _mic_cb
  │   └── push to mic_q (or silence if muted)
  │
  ├── sender task: mic_q ──▶ dg_ws.send() (continuous)
  │
  ├── _listen(): async for msg in dg_ws
  │   └── wait for speech_final or UtteranceEnd (with armed guard)
  │
  ├── _one_turn(): Groq stream → full text → Cartesia stream → speaker
  │   └── _report(): print latency table on first TTS byte
  │
  └── sounddevice.RawOutputStream (24kHz, int16)
      └── out.write(pcm_bytes) via asyncio.to_thread
```

### 5.4 `evaluator.py` — Async Background Grader

**Design principle:** The evaluator runs on a separate asyncio task and
communicates via an unbounded queue. It NEVER blocks the voice loop.

```
Voice Loop                           Evaluator Task
    │                                      │
    ├── evaluator.submit(stage, q, a) ──▶  queue.put_nowait()
    │   (non-blocking, returns instantly)  │
    │                                      ├── queue.get() (awaits)
    │   ... voice continues ...            ├── Claude Sonnet API call
    │                                      ├── parse JSON response
    │                                      ├── track token usage
    │                                      ├── db.insert_evaluation()
    │                                      └── loop
    │
    ├── evaluator.stop() ──▶ queue.put(None)
    │                        task exits
    └── evaluator.final_report()
          └── { records, eval_cost_usd, eval_tokens }
```

**Rubric (4 dimensions, 1-10 each):**
- `communication_clarity` — how clearly they explained
- `technical_accuracy` — correctness of claims
- `depth_of_reasoning` — did they go beyond surface level
- `ownership` — did they speak to THEIR contribution vs the team's

**Multilingual:** The rubric explicitly instructs Claude not to penalize for
non-English responses and to evaluate substance regardless of language.

### 5.5 `summary.py` — Post-Interview Report

Called after the session ends. Takes all evaluator records and produces a
structured recommendation.

```
evaluator records (per-turn scores)
        │
        ▼
  Claude Opus API
        │
        ▼
  JSON report:
    ├── overall_recommendation: strong_hire | hire | lean_hire | no_hire | strong_no_hire
    ├── confidence: 0.0–1.0
    ├── headline: one sentence
    ├── strengths: string[]
    ├── concerns: string[]
    ├── per_stage: { rapport, resume, technical, behavioral }
    ├── recommended_next_step: string
    └── interview_cost_usd: number
```

### 5.6 `costs.py` — Language Mapping & Cost Tracking

**Two responsibilities:**

1. **Language registry.** Maps ISO 639-1 codes to provider-specific codes:
```
SUPPORTED_LANGUAGES = {
    "en" → { deepgram: "en",  cartesia: "en",  name: "English"   }
    "hi" → { deepgram: "hi",  cartesia: "hi",  name: "Hindi"     }
    "ta" → { deepgram: "ta",  cartesia: "ta",  name: "Tamil"     }
    ...  (9 total)
}
```

2. **Cost estimation.** Per-API pricing constants + `TurnCost` /
   `SessionCostTracker` dataclasses that compute USD cost from raw usage
   metrics:
```
TurnCost
  ├── stt_audio_sec → DEEPGRAM_COST_PER_MIN
  ├── llm_input_tokens + llm_output_tokens → GROQ pricing
  ├── tts_characters → CARTESIA_COST_PER_CHAR
  └── eval_input_tokens + eval_output_tokens → ANTHROPIC pricing
```

### 5.7 `db.py` — SQLite Persistence

Thread-safe via `threading.Lock`. Four tables (see section 8).

### 5.8 `token_server.py` — FastAPI Backend

REST API for the web frontend. Responsibilities:
- Create LiveKit rooms with candidate metadata
- Mint JWTs for candidate browser sessions
- Expose session listing, detail, cost, and summary endpoints
- Validate language against supported list

### 5.9 `recording.py` — S3 Recording

Optional. Uses LiveKit Egress API to record room audio as OGG to S3.
Only activates when `S3_BUCKET` env var is set.

### 5.10 `web/` — Next.js Frontend

Single-page app with two views:
1. **Intake form** — name, language (dropdown), role, technical prompt, resume
2. **Interview room** — LiveKit voice assistant with bar visualizer

---

## 6. Data Flow Diagrams

### 6.1 Session Lifecycle (WebRTC Mode)

```
 ┌─────────┐    POST /start-interview     ┌──────────────┐
 │ Browser │ ─────────────────────────────▶│ Token Server │
 │         │   {name, language, role,      │   (FastAPI)  │
 │         │    prompt, resume}            │              │
 │         │◀───────────────────────────── │              │
 │         │   {token, url, session_id}    │              │
 │         │                               │   Creates:   │
 │         │                               │   - LK room  │
 │         │                               │   - DB session│
 │         │                               │   - JWT      │
 └────┬────┘                               └──────────────┘
      │
      │ WebRTC connect (token + url)
      ▼
 ┌──────────┐                              ┌──────────────┐
 │ LiveKit  │   job dispatched             │  agent.py    │
 │  Cloud   │ ─────────────────────────────▶│  entrypoint  │
 │          │   room metadata              │              │
 │          │   (candidate payload)        │  loads:      │
 │          │                              │  - language  │
 │          │◀─────── audio (WebRTC) ──────│  - FSM       │
 │          │──────── audio (WebRTC) ──────▶  - evaluator │
 └──────────┘                              │  - recorder  │
                                           └──────┬───────┘
                                                  │
                              ┌────────────────────┼───────────────────┐
                              │                    │                   │
                              ▼                    ▼                   ▼
                        ┌───────────┐      ┌────────────┐     ┌─────────────┐
                        │ Evaluator │      │  SQLite    │     │  S3 (OGG)   │
                        │ (Claude)  │──────▶ sessions   │     │  recording  │
                        │ per-turn  │      │ evaluations│     └─────────────┘
                        └───────────┘      │ costs      │
                              │            └────────────┘
                              ▼
                        ┌───────────┐
                        │  Summary  │
                        │ (Claude   │
                        │  Opus)    │
                        └───────────┘
```

### 6.2 Single Turn Data Flow (Live Demo)

```
Candidate speaks                    Pipeline
─────────────────                   ────────
"I optimized the                    Mic (16kHz PCM)
 database queries"                       │
       │                                 ▼
       │                          mic_q (asyncio.Queue)
       │                                 │
       │                                 ▼
       │                          Deepgram WebSocket
       │                          ┌─────────────────────┐
       │                          │ interim: "I optim"  │
       │                          │ interim: "I optimi" │
       │                          │ is_final: "I optim" │
       │                          │ speech_final: true   │──── t_speech_end
       │                          └─────────────────────┘
       │                                 │
       │                                 ▼  (0-1ms gap)
       │                          Groq Llama-3.1-70B
       │                          ┌─────────────────────┐
       │                          │ stream=True          │
       │                          │ TTFT: ~170ms         │──── t_llm_ttft
       │                          │ token: "That"        │
       │                          │ token: "'s"          │
       │                          │ token: " a"          │
       │                          │ ...                  │
       │                          │ full response done   │──── t_llm_done
       │                          └─────────────────────┘
       │                                 │
       │                                 ▼  (0ms gap)
       │                          Cartesia Sonic-2
       │                          ┌─────────────────────┐
       │                          │ POST /tts/bytes      │
       │                          │ language: "en"       │
       │                          │ TTFB: ~240ms         │──── t_tts_ttfb
       │                          │ PCM chunk 1          │──── WRITE TO SPEAKER
       │                          │ PCM chunk 2          │──── WRITE TO SPEAKER
       │                          │ ...                  │
       │                          └─────────────────────┘
       │                                 │
       │                                 ▼
       │                          LATENCY TABLE PRINTED
       │                          total = t_tts_ttfb - t_speech_end
       │                          ≈ 510ms ✅
       │
       │                          Cost tracked:
       │                          TurnCost(llm_tokens, tts_chars)
       │                          added to SessionCostTracker
```

---

## 7. State Machine — Interview FSM

### Stage Transition Diagram

```
                    ┌──────────────────────────────────────────────────┐
                    │                                                  │
                    ▼                                                  │
              ┌──────────┐    advance    ┌────────────────┐    advance│
   start ──▶  │ RAPPORT  │ ───────────▶  │ RESUME_DEEP    │ ──────────┤
              │          │               │ _DIVE          │           │
              │ goal:    │               │ goal:          │           │
              │ relax    │               │ 2-3 probing   │           │
              │ candidate│               │ questions on  │           │
              │ ≤25 words│               │ resume        │           │
              └──────────┘               │ ≤30 words     │           │
                                         └────────────────┘           │
                                                                      │
              ┌──────────┐    advance    ┌────────────────┐           │
              │BEHAVIORAL│ ◀──────────── │ TECHNICAL      │ ◀─────────┘
              │          │               │                │
              │ goal:    │               │ goal:          │
              │ 1 STAR   │               │ ~5 min system  │
              │ question │               │ design / algo  │
              │ ≤25 words│               │ ≤30 words      │
              └────┬─────┘               └────────────────┘
                   │
                   │ advance
                   ▼
              ┌──────────────┐  advance  ┌──────────┐  advance  ┌──────┐
              │ CANDIDATE    │ ────────▶ │ WRAP_UP  │ ────────▶ │ DONE │
              │ _QUESTIONS   │           │          │           │      │
              │              │           │ thank +  │           │silent│
              │ open-ended   │           │ next     │           │      │
              │ Q&A          │           │ steps    │           │      │
              └──────────────┘           └──────────┘           └──────┘
```

### Stage Prompt Architecture

Each stage's system prompt follows this structure:

```
┌─────────────────────────────────────────────────────────────┐
│  STAGE INSTRUCTION                                          │
│  "You are Alex... Stage: TECHNICAL..."                      │
│  Role definition + stage-specific behavior + word limit     │
├─────────────────────────────────────────────────────────────┤
│  LANGUAGE INSTRUCTION (non-English only)                    │
│  "You MUST respond in Hindi. Code-switching is OK.          │
│   Technical terms may stay in English."                     │
├─────────────────────────────────────────────────────────────┤
│  CONTEXT BLOCK                                              │
│  Candidate: Priya                                           │
│  Resume: { current_role: ..., highlights: [...] }           │
│  Role: Senior Backend Engineer                              │
│  Technical prompt: Design a URL shortener...                │
│  Language: Hindi                                            │
└─────────────────────────────────────────────────────────────┘
```

---

## 8. Database Schema

```sql
┌─────────────────────────────────────────────────────────┐
│                        sessions                         │
├──────────────────┬──────────┬───────────────────────────┤
│ id               │ TEXT PK  │ UUID                      │
│ room             │ TEXT     │ LiveKit room name         │
│ candidate_name   │ TEXT     │                           │
│ role_context     │ TEXT     │                           │
│ technical_prompt │ TEXT     │                           │
│ resume_json      │ TEXT     │ JSON blob                 │
│ language         │ TEXT     │ "en", "hi", "ta", etc.    │
│ status           │ TEXT     │ "created" | "ended"       │
│ created_at       │ TEXT     │ ISO 8601 UTC              │
│ ended_at         │ TEXT     │ ISO 8601 UTC              │
│ recording_url    │ TEXT     │ s3://...ogg (nullable)    │
└──────────────────┴──────────┴───────────────────────────┘
         │ 1
         │
         │ N
┌─────────────────────────────────────────────────────────┐
│                      evaluations                        │
├──────────────────┬──────────┬───────────────────────────┤
│ id               │ INT PK   │ autoincrement             │
│ session_id       │ TEXT FK  │ → sessions.id             │
│ stage            │ TEXT     │ "technical", etc.         │
│ question         │ TEXT     │ Alex's question           │
│ answer           │ TEXT     │ candidate's answer        │
│ result_json      │ TEXT     │ {scores, notes, flags}    │
│ created_at       │ TEXT     │ ISO 8601 UTC              │
└──────────────────┴──────────┴───────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│                        costs                            │
├──────────────────┬──────────┬───────────────────────────┤
│ id               │ INT PK   │ autoincrement             │
│ session_id       │ TEXT FK  │ → sessions.id             │
│ turn_number      │ INT      │ 1-indexed                 │
│ stage            │ TEXT     │ current FSM stage         │
│ stt_cost         │ REAL     │ USD                       │
│ llm_cost         │ REAL     │ USD                       │
│ tts_cost         │ REAL     │ USD                       │
│ eval_cost        │ REAL     │ USD                       │
│ total_cost       │ REAL     │ USD                       │
│ detail_json      │ TEXT     │ full breakdown            │
│ created_at       │ TEXT     │ ISO 8601 UTC              │
└──────────────────┴──────────┴───────────────────────────┘

┌─────────────────────────────────────────────────────────┐
│                      summaries                          │
├──────────────────┬──────────┬───────────────────────────┤
│ session_id       │ TEXT PK  │ → sessions.id             │
│ report_json      │ TEXT     │ full hire recommendation  │
│ created_at       │ TEXT     │ ISO 8601 UTC              │
└──────────────────┴──────────┴───────────────────────────┘
```

---

## 9. API Surface

### Token Server REST API

| Method | Endpoint                          | Auth      | Purpose                              |
|--------|-----------------------------------|-----------|--------------------------------------|
| POST   | `/start-interview`                | API key   | Create room, mint JWT, return token  |
| GET    | `/sessions`                       | API key   | List all sessions (limit 50)         |
| GET    | `/sessions/{id}`                  | API key   | Session detail + evaluations         |
| GET    | `/sessions/{id}/costs`            | API key   | Per-turn cost breakdown              |
| POST   | `/sessions/{id}/summarize`        | API key   | Generate hire recommendation         |
| GET    | `/languages`                      | public    | List supported languages             |

### Request/Response: POST /start-interview

```json
// Request
{
  "candidate_name": "Priya",
  "language": "hi",                          // optional, default "en"
  "role_context": "Senior Backend Engineer", // optional
  "technical_prompt": "Design a ...",        // optional
  "resume": { ... }                          // optional
}

// Response
{
  "session_id": "uuid",
  "token": "jwt-for-livekit",
  "url": "wss://livekit-cloud-url",
  "room": "interview-abcd1234"
}
```

### LLM Tool Functions (agent.py)

| Function         | Parameters | Effect                                    |
|------------------|------------|-------------------------------------------|
| `advance_stage`  | none       | FSM transition, clear + swap system prompt|
| `flag_concern`   | reason:str | Submit red flag to evaluator queue         |

---

## 10. Multilingual Architecture

### Language Flow Through the Stack

```
User selects "Hindi" in browser
        │
        ▼
Frontend (page.tsx)
  form.language = "hi"
        │
        ▼
POST /start-interview { language: "hi" }
        │
        ▼
Token Server (token_server.py)
  validates "hi" ∈ SUPPORTED_LANGUAGES
  embeds in room metadata JSON
        │
        ▼
Agent (agent.py)
  reads meta["language"] = "hi"
        │
        ├──▶ deepgram.STT(language=deepgram_lang("hi"))  →  "hi"
        ├──▶ cartesia.TTS(language=cartesia_lang("hi"))  →  "hi"
        ├──▶ InterviewContext(language="hi")
        │       └── system_prompt() injects Hindi instruction
        ├──▶ greeting in English with "feel free to speak Hindi"
        └──▶ db.create_session(language="hi")
```

### Code-Switching Support

Indian tech interviews naturally mix English and the regional language.
The system handles this at multiple levels:

- **STT:** Deepgram's models handle code-switching within a language setting.
  A `language=hi` session will still transcribe English words correctly.
- **LLM:** The system prompt says "If the candidate code-switches between Hindi
  and English, match their style naturally. Technical terms may stay in English."
- **TTS:** Cartesia handles mixed-language text — English words in a Hindi
  response are pronounced with English phonetics.
- **Evaluator:** The rubric explicitly says "Do NOT penalise for using a
  non-English language."

### Supported Languages

| Code | Language   | Deepgram | Cartesia | Notes                          |
|------|-----------|----------|----------|--------------------------------|
| en   | English   | en       | en       | Default, fully tested          |
| hi   | Hindi     | hi       | hi       | Most common Indian L2          |
| ta   | Tamil     | ta       | ta       | South Indian, distinct script  |
| te   | Telugu    | te       | te       | South Indian                   |
| kn   | Kannada   | kn       | kn       | South Indian                   |
| ml   | Malayalam | ml       | ml       | South Indian                   |
| bn   | Bengali   | bn       | bn       | East Indian                    |
| gu   | Gujarati  | gu       | gu       | West Indian                    |
| mr   | Marathi   | mr       | mr       | West Indian                    |

---

## 11. Cost Tracking System

### Per-Turn Cost Model

Each conversation turn generates costs across 4 API providers:

```
                          ┌─────────────────────────────────────────┐
                          │           TurnCost                      │
                          ├─────────────────────────────────────────┤
Turn N ──────────────────▶│ stt_cost  = audio_sec/60 * $0.0043    │
                          │ llm_cost  = in_tok*$0.00000059         │
                          │           + out_tok*$0.00000079         │
                          │ tts_cost  = chars * $0.000085          │
                          │ eval_cost = in_tok*$0.000003           │
                          │           + out_tok*$0.000015           │
                          │                                        │
                          │ total = stt + llm + tts + eval          │
                          └─────────────────────────────────────────┘
```

### Estimated Cost Per Interview

For a typical 30-turn interview (~25 minutes):

| Component              | Unit Cost              | Estimated Usage     | Cost      |
|------------------------|------------------------|---------------------|-----------|
| Deepgram STT           | $0.0043/min            | 25 min              | $0.1075   |
| Groq LLM (70B)         | $0.59/$0.79 per 1M tok | ~3K in + 600 out    | $0.0022   |
| Cartesia TTS           | $0.085/1K chars        | ~3K chars           | $0.2550   |
| Claude Sonnet (eval)   | $3/$15 per 1M tok      | ~12K in + 6K out    | $0.1260   |
| Claude Opus (summary)  | $15/$75 per 1M tok     | ~4K in + 1K out     | $0.1350   |
| **Total**              |                        |                     | **~$0.63** |

---

## 12. Latency Budget & Measurement

### Target Budget

```
┌────────────────────────────────────┬──────────┐
│ Stage                              │ Budget   │
├────────────────────────────────────┼──────────┤
│ Silero VAD + semantic endpointing  │  ~200 ms │
│ Network overhead & routing         │   ~50 ms │
│ Groq LLM TTFT (70B on LPU)        │   ~70 ms │
│ Cartesia TTS first chunk           │  ~150 ms │
│ WebRTC playback buffer             │   ~50 ms │
├────────────────────────────────────┼──────────┤
│ TOTAL                              │ 520-650ms│
└────────────────────────────────────┴──────────┘
```

### What Is Measured vs. What Is Projected

```
benchmark.py measures:        live_demo.py measures:
  Groq TTFT  ─┐                 speech_final ──▶ first TTS byte
  Cartesia TTFB─┤ = measured     (includes Groq full + Cartesia TTFB)
               │
  + fixed overhead (360ms)
  = projected total
```

The live demo measures the true end-to-end metric: `speech_final` (Deepgram
says candidate stopped) to `first aiter_bytes yield` (first PCM sample ready
for the speaker). This is what the candidate perceives.

### Measurement Points in Code

```python
# live_demo.py — _one_turn()
t_speech_end   = time.perf_counter()    # Deepgram speech_final event
t_llm_start    = time.perf_counter()    # before groq.create()
t_llm_ttft     = time.perf_counter()    # first non-empty delta
t_llm_done     = time.perf_counter()    # stream exhausted
t_tts_start    = time.perf_counter()    # before http.stream()
t_tts_ttfb     = time.perf_counter()    # first aiter_bytes() yield

total = t_tts_ttfb - t_speech_end       # THE metric
```

---

## 13. Concurrency Model

```
                    asyncio event loop (single thread)
                    ┌─────────────────────────────────────────────┐
                    │                                             │
                    │  ┌──────────────────────────────────────┐  │
                    │  │ VOICE LOOP (hot path)                │  │
                    │  │                                      │  │
                    │  │  await dg_ws recv ──▶ groq stream    │  │
                    │  │                      ──▶ cartesia    │  │
                    │  │                          stream      │  │
                    │  │                          ──▶ speaker │  │
                    │  └──────────────────────────────────────┘  │
                    │                                             │
                    │  ┌──────────────────────────────────────┐  │
                    │  │ EVALUATOR TASK (background)          │  │
                    │  │                                      │  │
                    │  │  await queue.get()                   │  │
                    │  │  ──▶ anthropic API call              │  │
                    │  │  ──▶ db.insert (via to_thread)       │  │
                    │  └──────────────────────────────────────┘  │
                    │                                             │
                    │  ┌──────────────────────────────────────┐  │
                    │  │ DEEPGRAM SENDER TASK                 │  │
                    │  │                                      │  │
                    │  │  await mic_q.get()                   │  │
                    │  │  ──▶ dg_ws.send()                   │  │
                    │  └──────────────────────────────────────┘  │
                    │                                             │
                    │  ┌──────────────────────────────────────┐  │
                    │  │ SPEAKER WRITES (thread pool)         │  │
                    │  │                                      │  │
                    │  │  asyncio.to_thread(out.write, pcm)   │  │
                    │  │  (PortAudio blocks — must not block  │  │
                    │  │   the event loop)                    │  │
                    │  └──────────────────────────────────────┘  │
                    │                                             │
                    │  ┌──────────────────────────────────────┐  │
                    │  │ DB WRITES (thread pool)              │  │
                    │  │                                      │  │
                    │  │  asyncio.to_thread(db.insert_*)      │  │
                    │  │  (SQLite is not async — must use     │  │
                    │  │   thread + Lock)                     │  │
                    │  └──────────────────────────────────────┘  │
                    └─────────────────────────────────────────────┘

                    MIC CALLBACK (separate OS audio thread)
                    ┌─────────────────────────────────────────────┐
                    │  sounddevice callback → loop.call_soon_     │
                    │  threadsafe(mic_q.put_nowait, bytes)        │
                    └─────────────────────────────────────────────┘
```

**Key invariant:** The voice loop never `await`s anything that touches the
database, the evaluator, or the recording system. These all run on separate
tasks or thread pool executors.

---

## 14. External Service Dependencies

| Service     | Protocol  | Connection Model    | Latency Contribution | Failure Impact      |
|-------------|-----------|---------------------|----------------------|---------------------|
| Deepgram    | WebSocket | Persistent/session  | ~200ms (endpointing) | Cannot transcribe   |
| Groq        | HTTP/1.1  | Per-request stream  | ~170ms (TTFT)        | Cannot generate     |
| Cartesia    | HTTP/1.1  | Per-request stream  | ~240ms (TTFB)        | Cannot speak        |
| Anthropic   | HTTP/1.1  | Per-request (async) | N/A (background)     | No grading          |
| LiveKit     | WebSocket | Persistent/session  | ~50ms (transport)    | No WebRTC mode      |
| S3          | HTTP/1.1  | On start/stop       | N/A (recording)      | No recording        |

---

## 15. Security Model

| Concern                | Implementation                                         |
|------------------------|--------------------------------------------------------|
| API key protection     | Keys in `.env`, never in code. `.env.example` has blanks|
| Token server auth      | `X-API-Key` header, `secrets.compare_digest` (timing-safe)|
| LiveKit JWT            | Short-lived, scoped to specific room + identity         |
| CORS                   | Configurable via `ALLOWED_ORIGINS` env var              |
| SQLite                 | Local file, no network exposure                         |
| Candidate data         | In-memory during session, persisted to local SQLite only|
| Recording              | S3 with explicit credentials, not default chain         |

---

## 16. File-by-File Reference

```
Interview-agent/
├── .env.example          # Template for required environment variables
├── .env                  # Actual secrets (gitignored)
├── requirements.txt      # Python dependencies (pip)
│
├── costs.py              # Language registry + cost estimation (TurnCost, SessionCostTracker)
├── state_machine.py      # Interview FSM (7 stages, per-stage prompts, language injection)
├── db.py                 # SQLite DAL (sessions, evaluations, costs, summaries)
├── evaluator.py          # Async background grader (Claude Sonnet, rubric, token tracking)
├── summary.py            # Post-interview recommendation (Claude Opus)
├── recording.py          # Optional LiveKit Egress → S3
│
├── agent.py              # Production entrypoint — LiveKit VoicePipelineAgent
├── live_demo.py          # Terminal demo — mic → STT → LLM → TTS → speaker
├── benchmark.py          # Headless latency proof — statistical distribution
│
├── token_server.py       # FastAPI backend — rooms, JWTs, sessions, costs API
├── demo_candidate.json   # Sample candidate payload (Priya, Backend Engineer)
│
├── web/                  # Next.js 14 frontend
│   ├── package.json      # Dependencies (@livekit/components-react, etc.)
│   ├── next.config.js    # { reactStrictMode: true }
│   ├── tsconfig.json
│   └── app/
│       ├── layout.tsx    # Root layout (dark theme, system font)
│       └── page.tsx      # Intake form + LiveKit voice assistant room
│
└── reports/              # Auto-generated per-session JSON reports (gitignored)
    └── {session-id}.json
```

---

## 17. Failure Modes & Resilience

| Failure                           | Effect                              | Mitigation                              |
|-----------------------------------|-------------------------------------|-----------------------------------------|
| Deepgram WS drops                 | STT stops, turn hangs               | Reconnect logic needed (not implemented)|
| Groq API timeout                  | Turn hangs on LLM stream            | httpx timeout=30s, user sees silence    |
| Cartesia API error                | No TTS output for turn              | Exception logged, mic unmutes           |
| Anthropic API error (evaluator)   | One eval skipped                    | Exception caught, worker continues      |
| SQLite lock contention            | Brief write delay                   | threading.Lock serializes, never blocks voice|
| Mic not available                 | sounddevice raises on stream.start  | Crash with error message                |
| LiveKit room disconnect           | WebRTC session ends                 | Agent shutdown handler saves report     |
| S3 credentials missing            | Recording silently skipped          | `if not S3_BUCKET: return None`         |
| Cold TLS handshake (first turn)   | +200ms on first turn only           | Benchmark does warmup, live demo ignores|

---

## 18. Known Limitations

1. **No reconnection logic.** If Deepgram/Groq/Cartesia drop mid-session,
   the turn hangs. Production needs retry + circuit breaker.
2. **Single voice.** Cartesia voice ID is hardcoded. Indian language voices
   may need different voice IDs for natural prosody.
3. **No acoustic echo cancellation.** Headphones required. Alex hearing
   himself causes a feedback loop.
4. **Evaluator is fire-and-forget.** If the evaluator falls behind (slow
   Anthropic API), evaluations queue up. No backpressure.
5. **SQLite is single-node.** Cannot scale horizontally. For production,
   replace with Postgres.
6. **Benchmark doesn't measure STT latency.** Only LLM + TTS. STT
   contribution (Deepgram endpointing) is estimated from vendor docs.
7. **Barge-in only in agent.py.** The live demo mutes the mic during TTS.
   True barge-in (interrupt Alex mid-sentence) requires full-duplex audio
   + conversation history truncation.
8. **No rate limiting on token server.** API key auth only, no per-IP or
   per-session throttling.

---

## 19. Extension Points

| Extension                    | Where to Modify                          | Complexity |
|------------------------------|------------------------------------------|------------|
| Add a new language           | `costs.py` SUPPORTED_LANGUAGES + frontend| Low        |
| Custom evaluator rubric      | `evaluator.py` RUBRIC constant           | Low        |
| Different LLM provider       | `agent.py` / `live_demo.py` LLM init     | Medium     |
| WebSocket TTS (lower TTFB)   | `live_demo.py` Cartesia streaming        | Medium     |
| Postgres instead of SQLite   | `db.py` connection + queries             | Medium     |
| Panel interviews (2+ agents) | New orchestrator above `agent.py`        | High       |
| Face tracking / gaze         | New video pipeline alongside audio       | High       |
| Custom voice per language    | `costs.py` voice ID mapping + TTS init   | Low        |
| Webhook on session end       | `agent.py` finally block                 | Low        |
| Real-time dashboard          | WebSocket from agent → frontend          | Medium     |
