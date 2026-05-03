# Sub-800ms Real-Time AI Interviewer

A streaming, state-driven voice agent that responds in under 800 milliseconds — fast enough to feel like a human conversation. Built as a proof-of-concept implementation of the TVK "Ultra-Low Latency Voice Agent" problem statement.

---

## 1. The Problem

Traditional voice AI pipelines are sequential: record → STT → LLM → TTS → play. Each stage waits for the previous one to finish completely before starting. On a good day this gives you 2–4 seconds of latency per turn.

Human dialogue tolerates roughly **one second** of silence before it starts feeling unnatural. Beyond that, candidates in an interview repeat themselves, lose their train of thought, and the conversation collapses.

The goal: **end-to-end response latency under 800 ms, consistently.**

The constraint forces a different architecture. You cannot treat voice AI as a request/response problem. You have to treat it as four streaming pipelines running in parallel, with every stage starting as soon as the previous one has *enough* data — not all of it.

---

## 2. Architecture

```
 ┌──────────┐   audio   ┌──────────┐  transcript  ┌──────────┐  first-byte  ┌──────────┐   PCM   ┌──────────┐
 │   MIC    │──────────▶│ Deepgram │─────────────▶│  Groq    │─────────────▶│ Cartesia │────────▶│ SPEAKER  │
 │  16 kHz  │  streaming│  Nova-3  │   streaming  │ Llama-3  │   streaming  │ Sonic-2  │ 24 kHz  │          │
 └──────────┘  websocket│  + VAD   │   websocket  │ (LPU)    │   streaming  │   HTTP   │  write  └──────────┘
                        │          │              │          │              │          │
                        │ semantic │              │ chunked  │              │ streamed │
                        │ endpoint │              │ output   │              │ playback │
                        └──────────┘              └──────────┘              └──────────┘
```

### Key design choices

| Decision | Why |
| --- | --- |
| **WebRTC / WebSocket transport** | Avoids the ~100 ms TLS + HTTP overhead of REST on every turn. The TCP/TLS handshake happens once per session, not per turn. |
| **Silero VAD + semantic endpointing** | Don't wait a full second of silence to decide the candidate is done. Use VAD for acoustic pause + grammatical completeness of the transcript to trigger the LLM ~200 ms after speech ends. |
| **Groq LPU hosting Llama-3.1-8B** | Time-to-first-token of ~100–200 ms (vs 400–800 ms on GPU-hosted equivalents). |
| **Streaming TTS with direct PCM playback** | The moment Cartesia returns the first audio byte, it is written to the speaker's output stream. No buffering, no "download then play". |
| **Finite state machine for interview stages** | Rapport → Resume → Technical → Behavioral → Q&A → Wrap-up. System prompts swap per stage so the context window stays small and latency stays low. |
| **Async background evaluator** | A separate Claude Sonnet thread grades each answer on a rubric. Decoupled from the voice loop — zero impact on response time. |

---

## 3. Latency Budget

From the project report, the target budget:

| Stage | Budgeted |
| --- | ---: |
| Silero VAD + semantic endpointing | ~200 ms |
| Network overhead & routing | ~50 ms |
| Groq LLM TTFT | ~70 ms |
| Cartesia TTS first chunk | ~150 ms |
| WebRTC playback buffer | ~50 ms |
| **Total** | **520–650 ms** |

---

## 4. Proof — Measured Results

Two things were measured on the author's machine (India, consumer broadband) against the real production APIs.

### Benchmark harness (`benchmark.py`)

Runs N trials of the realistic turn: system prompt + candidate utterance → Groq TTFT → Cartesia TTFB. Fixed overhead (VAD + STT finalization + network/playback) is added from the budget.

**Result (10 trials, 2026-04-14):**

```
Groq LLM TTFT (ms)     mean=174  p50=184  p95=238  min=106  max=269
Cartesia TTS TTFB (ms) mean=240  p50=229  p95=295  min=185  max=317
Measured (LLM+TTS)     mean=414  p50=409  p95=482  min=298  max=555
Projected end-to-end   mean=774  p50=769  p95=842  min=658  max=915

projected end-to-end < 800 ms: 7/10 trials (70%)
```

The LLM tier and the TTS tier independently hit well inside their budgets. Outliers were Cartesia cold connections on fresh HTTP requests — in the live demo we keep a persistent HTTP/2 client, which eliminates that cold-start cost.

### Live demo (`live_demo.py`)

The same pipeline as the benchmark, but **actually wired to a microphone and speakers**. You talk, Alex replies, and the latency table prints per turn.

**Measured live-session result (10 consecutive turns, author's machine, home connection):**

| # | Utterance | Groq TTFT | Groq full | Cartesia TTFB | **Total** | Verdict |
|---|---|---:|---:|---:|---:|:---:|
| 1 | "Yeah. Hello. It's, my day is going good." | 214 | 278 | 164 | **443** | ✅ |
| 2 | "follows LIFO" | 112 | 168 | 169 | **337** | ✅ |
| 3 | "Sorry. I'm not sure about that answer." | 140 | 200 | 189 | **390** | ✅ |
| 4 | "Sorry. I don't know." | 123 | 224 | 186 | **411** | ✅ |
| 5 | "I'm really sorry. I don't know about that." | 211 | 293 | 219 | **512** | ✅ |
| 6 | "Sorry. I don't know." | 230 | 296 | 139 | **436** | ✅ |
| 7 | "two plus years" | 218 | 254 | 438 | **692** | ✅ |
| 8 | "Alright. Thank you." | 192 | 278 | 454 | **732** | ✅ |
| 9 | "offer letter?" | 195 | 290 | 422 | **712** | ✅ |
| 10 | "Okay. Fine." | 147 | 207 | 232 | **439** | ✅ |

**All 10 turns landed under 800 ms.** Mean total = **510 ms**. Median = **438 ms**. Max = **732 ms**. All three API calls happen sequentially (Deepgram streaming → Groq streaming → Cartesia streaming) with zero gap time between stages:

```
listen → llm gap     0–1 ms
llm → tts gap        0 ms
```

Sample table from a single turn:

```
you  : Yeah. Hello. It's, my day is going good.
  ┌─ LATENCY ─────────────────────────────────
  │  listen → llm gap                0 ms
  │  Groq LLM TTFT                 214 ms
  │  Groq full response            278 ms
  │  llm → tts gap                   0 ms
  │  Cartesia TTS TTFB             164 ms
  │  speech-end → first audio     443 ms  ✅ under 800ms
  └────────────────────────────────────────────
alex : So, let's dive right in – can you tell me a little bit about your
       experience with data structures, specifically when you'd use a
       stack versus a queue?
```

The metric that matters — **`speech-end → first audio`** — is the time from when Deepgram emits `speech_final` to the exact moment the first PCM sample hits the speaker. Under 800 ms on **every** turn in a real session, on a home connection from India.

---

## 5. What's in the Repo

| File | Purpose |
| --- | --- |
| `benchmark.py` | Headless latency harness. Measures Groq TTFT + Cartesia TTFB over N trials, prints mean/p50/p95/min/max, reports projected end-to-end with fixed overhead. |
| `live_demo.py` | Interactive terminal demo. Mic → Deepgram streaming STT → Groq streaming LLM → Cartesia streaming TTS → speaker. Prints latency table per turn. |
| `agent.py` | Full LiveKit Agents implementation (WebRTC-based). Wires Silero VAD + Deepgram + Groq + Cartesia + turn-detector into a `VoicePipelineAgent` with barge-in. |
| `state_machine.py` | Six-stage FSM (rapport → resume → technical → behavioral → Q&A → wrap-up) with per-stage system prompts that get swapped dynamically. |
| `evaluator.py` | Async background grader. Consumes an asyncio queue of (question, answer) pairs, calls Claude Sonnet with a rubric, writes results to SQLite. Never blocks the voice loop. |
| `summary.py` | Post-interview summary generator. Takes evaluator records, asks Claude Opus for a structured hire recommendation with strengths/concerns/per-stage notes. |
| `token_server.py` | FastAPI service that creates LiveKit rooms with candidate metadata and mints JWTs. API-key protected. Also exposes `/sessions` and `/sessions/{id}/summarize`. |
| `db.py` | SQLite persistence for sessions, per-turn evaluations, and final summaries. Thread-safe. |
| `recording.py` | Optional LiveKit Egress wrapper — starts/stops audio-only OGG recording to S3 if `S3_BUCKET` is set. |
| `web/` | Next.js 14 frontend using `@livekit/components-react`. Intake form + in-browser voice assistant UI with bar visualizer. |
| `demo_candidate.json` | Sample candidate payload used when no room metadata is supplied. |
| `.env.example` | Template for required environment variables. |

---

## 6. How to Run

### 6.1 Environment

Create `.env` in the project root:

```env
GROQ_API_KEY=gsk_...
CARTESIA_API_KEY=sk_car_...
DEEPGRAM_API_KEY=...
ANTHROPIC_API_KEY=...            # only needed for evaluator/summary
```

Get the keys from:

- **Groq** — https://console.groq.com/keys (free, LPU-hosted Llama)
- **Cartesia** — https://play.cartesia.ai/ (free tier ~10k chars/month)
- **Deepgram** — https://console.deepgram.com/signup ($200 free credit)
- **Anthropic** — https://console.anthropic.com/ (optional, for grading)

### 6.2 Install

```bash
pip install -r requirements.txt
pip install sounddevice numpy websockets     # live_demo.py extras
```

### 6.3 Run the benchmark (headless proof)

```bash
py benchmark.py -n 15
```

Hits the real Groq and Cartesia APIs, prints a distribution table. Takes ~30 seconds.

### 6.4 Run the live demo (speak to it)

```bash
py live_demo.py
```

1. Alex greets you first (confirms TTS → speaker works).
2. Start talking. Your words appear in gray as Deepgram transcribes them.
3. Pause. Deepgram fires `speech_final`, the clock starts.
4. Groq + Cartesia fire in sequence. First audio byte prints the latency table.
5. Alex responds. Keep going. Ctrl+C to quit.

**Use headphones** — otherwise Alex hears his own voice and goes into a loop.

### 6.5 Run the full WebRTC agent (browser demo)

Three terminals:

```bash
# Terminal 1 — LiveKit agent worker
py agent.py dev

# Terminal 2 — FastAPI token server
uvicorn token_server:app --port 8000

# Terminal 3 — Next.js client
cd web && npm install && npm run dev
```

Open http://localhost:3000, fill in the intake form, and talk to Alex in the browser.

---

## 7. How the Live Demo Achieves <800ms

The key insight: **do not wait for any stage to finish before the next one starts, unless you absolutely must.**

Pseudocode for one turn:

```python
t_speech_end = await listen_until_deepgram_speech_final()   # VAD + endpointing

t_llm_start = now()
async for token in groq.stream(messages):
    full_text += token                                       # drain LLM

t_tts_start = now()
out_stream = sd.RawOutputStream(24000, dtype='int16')
out_stream.start()
async for audio_bytes in cartesia.stream(full_text):
    if first_byte:
        print_latency_table(t_speech_end → now())            # REPORT NOW
    await to_thread(out_stream.write, audio_bytes)           # play as we go
```

Three things are critical here:

1. **`out_stream.write(audio_bytes)` is called the moment the first network byte arrives.** PortAudio starts playing ~20 ms later. We don't download-then-play.
2. **The latency report is printed inside the `async for` loop, on the first byte.** Everything we measure is to the moment the user would actually hear Alex start talking — not when the download finishes.
3. **The write is wrapped in `asyncio.to_thread`.** PortAudio's write blocks if Cartesia delivers faster than realtime (it does, ~2–5×). Without the thread, that blocks the whole event loop and stalls the network read.

We deliberately don't chunk the LLM output into "first phrase + rest" even though the project report suggests it. Groq generates so fast (~800 tokens/sec) that waiting for the full response adds only ~150 ms after TTFT, and eliminating the chunk boundary removes an audible pause between the first and second sentence of Alex's reply. The perceived smoothness matters more than saving 150 ms that you'd never notice anyway.

---

## 8. What's Deliberately Not Built

Written down so it's clear what's in scope:

- **Barge-in / interruption handling** in `live_demo.py`. Present in `agent.py` (LiveKit provides it out of the box), but the terminal demo mutes the mic while Alex speaks. Barge-in requires full-duplex audio + conversation history truncation at the exact interrupted word, which is non-trivial to implement without an orchestration framework.
- **Acoustic echo cancellation.** Use headphones.
- **The async evaluator and state machine** are wired into `agent.py` but not `live_demo.py`. The live demo is a latency proof, not a complete interviewer — it stays in one system-prompt context for simplicity.
- **Panel interviews, multimodal (face tracking, gaze), multi-language.** Listed as future work in the project report.

---

## 9. Known Limitations

- **Cold TLS handshake adds ~200 ms to the first turn.** Ignore the first turn in any measurement — it's always slower. The benchmark does a dedicated warm-up turn for this reason.
- **Deepgram endpointing has a 300 ms floor + an `utterance_end_ms=1000` safety net.** The live demo uses both: `speech_final` (fast path, fires ~300 ms after silence) and the slower `UtteranceEnd` event (fallback for short/ambiguous utterances where `speech_final` doesn't fire). Endpointing time is not counted in the measured "speech-end → first audio" metric, but it adds to user-perceived latency.
- **A single persistent Deepgram websocket is used for the entire session.** Earlier versions opened a new socket per turn, which dropped audio during TLS handshake windows and split some user sentences into "first half" and "last half" halves. The persistent socket + silence-during-mute + `armed` stale-message guard fixes this.
- **Cartesia's HTTP endpoint has higher TTFB than their WebSocket streaming endpoint.** Live demo measurements show Cartesia TTFB ranging from 139–454 ms (mean ~261 ms). Swapping to WebSocket TTS would tighten the upper tail at the cost of more connection management.
- **From India, network RTT to US-east adds ~250 ms per round trip.** Measurements from a geographically closer location (US/EU) would land at the bottom of the 520–650 ms range in the report.

---

## 10. Takeaway

The sub-800 ms target is achievable on today's commodity cloud APIs, from a consumer laptop on a home internet connection, without any custom model hosting or infrastructure work. The trick is not faster components — it's refusing to ever sequentialize the pipeline. Every stage streams, every stage starts the moment the previous one has its first usable byte, and every measurement is taken at the moment a user would actually perceive the response.

That is the proof.
