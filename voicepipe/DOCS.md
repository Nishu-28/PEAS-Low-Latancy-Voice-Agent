# VoicePipe — Phase 1 Documentation

**Ultra-low-latency voice agent pipeline SDK**
Sub-800ms response times. 9 Indian languages. 15 swappable providers.

---

## Table of Contents

- [Overview](#overview)
- [Architecture](#architecture)
- [Quick Start](#quick-start)
- [Providers](#providers)
- [Pipeline Configuration](#pipeline-configuration)
- [Events & Callbacks](#events--callbacks)
- [Language Support](#language-support)
- [Cost Tracking](#cost-tracking)
- [Latency Tracking](#latency-tracking)
- [Managed API Server](#managed-api-server)
- [Transport Layer](#transport-layer)
- [Building Custom Providers](#building-custom-providers)
- [Deployment](#deployment)
- [Provider Comparison](#provider-comparison)
- [API Reference](#api-reference)

---

## Overview

VoicePipe is an open-source SDK that orchestrates Speech-to-Text, LLM, and Text-to-Speech providers into a single streaming pipeline optimized for voice agents. It handles:

- **Streaming orchestration** — audio flows through STT → LLM → TTS without batch waits
- **Provider abstraction** — swap any provider with one line of code
- **Latency tracking** — per-stage millisecond breakdown on every turn
- **Cost metering** — per-turn USD cost tracking across all providers
- **Interruption handling** — natural conversation flow with barge-in support
- **Indian language routing** — auto-selects the best TTS provider per language

### What VoicePipe is NOT

- Not a complete voice agent framework (no dialog management, no NLU)
- Not a telephony platform (use Twilio/Vonage as transport, VoicePipe as the brain)
- Not an LLM — it orchestrates existing LLM providers

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  Your Application                                           │
│  (Interview bot, customer support, voice commerce, etc.)    │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│  VoicePipeline (core orchestrator)                          │
│  ┌────────┐  ┌────────┐  ┌────────┐  ┌────────┐           │
│  │  VAD   │→│  STT   │→│  LLM   │→│  TTS   │           │
│  │Silero  │  │Deepgram│  │ Groq   │  │Cartesia│           │
│  │        │  │Assembly│  │OpenAI  │  │Sarvam  │           │
│  │        │  │Azure   │  │Claude  │  │11Labs  │           │
│  │        │  │Whisper │  │Cerebras│  │Azure   │           │
│  │        │  │        │  │Together│  │PlayHT  │           │
│  │        │  │        │  │        │  │DG Aura │           │
│  └────────┘  └────────┘  └────────┘  └────────┘           │
│                                                             │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐        │
│  │  Latency    │  │    Cost     │  │  Language   │        │
│  │  Tracker    │  │   Meter     │  │   Router    │        │
│  └─────────────┘  └─────────────┘  └─────────────┘        │
└──────────────────────────┬──────────────────────────────────┘
                           │
┌──────────────────────────▼──────────────────────────────────┐
│  Transport Layer                                            │
│  ┌───────────┐  ┌───────────┐  ┌───────────┐              │
│  │ WebSocket │  │  LiveKit  │  │  Twilio   │              │
│  │ (managed) │  │ (WebRTC)  │  │ (PSTN)    │              │
│  └───────────┘  └───────────┘  └───────────┘              │
└─────────────────────────────────────────────────────────────┘
```

### Pipeline flow for one turn

```
User speaks → Mic captures PCM audio
  → feed_audio() pushes to STT provider (streaming WebSocket)
  → STT emits interim transcripts, then speech_end event
  → Pipeline builds LLM prompt and calls stream()
  → LLM streams tokens back (TTFT ~100-200ms on Groq)
  → Full response text sent to TTS provider
  → TTS streams PCM audio back (TTFB ~100-150ms on Cartesia)
  → Audio chunks pushed to registered sinks (speaker, WebSocket, etc.)
  → Turn complete event emitted with latency + cost breakdown
```

---

## Quick Start

### Installation

```bash
# Minimal (Groq + Deepgram + Cartesia — the fastest stack)
pip install voicepipe[groq]

# With Indian language support (adds Sarvam TTS)
pip install voicepipe[groq,sarvam]

# Everything including the managed API server
pip install voicepipe[all]
```

### 10-Line Voice Agent

```python
import asyncio, os
from voicepipe import VoicePipeline, PipelineConfig
from voicepipe.providers.stt import DeepgramSTT
from voicepipe.providers.llm import GroqLLM
from voicepipe.providers.tts import CartesiaTTS

pipe = VoicePipeline(
    stt=DeepgramSTT(api_key=os.environ["DEEPGRAM_API_KEY"]),
    llm=GroqLLM(api_key=os.environ["GROQ_API_KEY"]),
    tts=CartesiaTTS(api_key=os.environ["CARTESIA_API_KEY"]),
    config=PipelineConfig(system_prompt="You are a helpful assistant."),
)
```

### With audio I/O (local demo)

```python
import sounddevice as sd

# Output: play audio through speaker
out = sd.RawOutputStream(samplerate=24000, channels=1, dtype="int16")
out.start()
pipe.on_audio(lambda chunk: asyncio.to_thread(out.write, chunk))

# Event handler
pipe.on_event(lambda e: print(e) if hasattr(e, 'turn') else None)

# Start pipeline
await pipe.start()
await pipe.say("Hello! How can I help you?")

# Feed audio from microphone
while True:
    chunk = await mic_queue.get()
    await pipe.feed_audio(chunk)
```

---

## Providers

### STT Providers

| Provider | Class | Latency | Cost/min | Languages | Streaming |
|----------|-------|---------|----------|-----------|-----------|
| **Deepgram Nova-3** | `DeepgramSTT` | ~80ms finalization | $0.0043 | 36+ | True (WebSocket) |
| **AssemblyAI** | `AssemblyAISTT` | ~100ms | $0.0108 | 15+ | True (WebSocket) |
| **Azure Speech** | `AzureSpeechSTT` | ~150ms | $0.0167 | 100+ | True (SDK push) |
| **Whisper (Groq)** | `WhisperSTT` | ~500ms | $0.011 | 50+ | Pseudo (batched) |

**Recommended:** Deepgram Nova-3 for lowest latency. AssemblyAI as a fallback.

```python
# Deepgram (default, fastest)
stt = DeepgramSTT(api_key="...", model="nova-3", language="hi")

# AssemblyAI
from voicepipe.providers.stt.assemblyai import AssemblyAISTT
stt = AssemblyAISTT(api_key="...", word_boost=["kubernetes", "terraform"])

# Azure (enterprise, on-prem capable)
from voicepipe.providers.stt.azure_speech import AzureSpeechSTT
stt = AzureSpeechSTT(subscription_key="...", region="eastus", language="hi-IN")

# Whisper via Groq (cheapest, higher latency)
from voicepipe.providers.stt.whisper_live import WhisperSTT
stt = WhisperSTT(api_key="...", model="whisper-large-v3-turbo")
```

### LLM Providers

| Provider | Class | TTFT | Cost (in/out per 1M) | Models |
|----------|-------|------|----------------------|--------|
| **Groq** | `GroqLLM` | ~100-200ms | $0.59 / $0.79 | Llama 3.3 70B, 8B |
| **Cerebras** | `CerebrasLLM` | ~50-100ms | $0.85 / $1.20 | Llama 3.3 70B |
| **Together** | `TogetherLLM` | ~200-400ms | $0.88 / $0.88 | Llama, Qwen, DeepSeek |
| **OpenAI** | `OpenAILLM` | ~300-600ms | $0.15 / $0.60 | GPT-4o-mini, GPT-4.1 |
| **Anthropic** | `AnthropicLLM` | ~500-800ms | $0.80 / $4.00 | Claude Haiku, Sonnet |

**Recommended:** Groq or Cerebras for sub-800ms total pipeline. Anthropic for quality-critical use cases.

```python
# Groq (default, best speed/quality ratio)
llm = GroqLLM(api_key="...", model="llama-3.3-70b-versatile")

# Cerebras (fastest raw TTFT)
from voicepipe.providers.llm.cerebras import CerebrasLLM
llm = CerebrasLLM(api_key="...", model="llama-3.3-70b")

# Anthropic Claude (highest quality)
from voicepipe.providers.llm.anthropic import AnthropicLLM
llm = AnthropicLLM(api_key="...", model="claude-haiku-4-5-20251001")

# Together AI (widest model selection)
from voicepipe.providers.llm.together import TogetherLLM
llm = TogetherLLM(api_key="...", model="deepseek-ai/DeepSeek-V3")

# OpenAI / Azure OpenAI / local vLLM
llm = OpenAILLM(api_key="...", model="gpt-4o-mini")
llm = OpenAILLM(api_key="...", base_url="http://localhost:8000/v1")
```

### TTS Providers

| Provider | Class | TTFB | Cost/1k chars | Languages | Streaming |
|----------|-------|------|---------------|-----------|-----------|
| **Cartesia Sonic** | `CartesiaTTS` | ~100-150ms | $0.085 | 10+ | True |
| **Sarvam Bulbul** | `SarvamTTS` | ~200-400ms | $0.00036 | 10 Indian | Batch |
| **Deepgram Aura** | `DeepgramTTS` | ~150-250ms | $0.0135 | English | True |
| **ElevenLabs** | `ElevenLabsTTS` | ~200-400ms | $0.30 | 29+ | True |
| **Azure Neural** | `AzureTTS` | ~200-500ms | $0.016 | 140+ | True |
| **PlayHT** | `PlayHTTTS` | ~200-300ms | $0.05 | 20+ | True |

**Recommended:** Cartesia for English/Hindi (fastest). Sarvam for other Indian languages (cheapest). ElevenLabs for premium voice quality.

```python
# Cartesia (default, fastest streaming)
tts = CartesiaTTS(api_key="...", voice_id="a0e9...", model="sonic-2")

# Sarvam (Indian languages, cheapest)
from voicepipe.providers.tts.sarvam import SarvamTTS
tts = SarvamTTS(api_key="...", language_code="ta-IN", speaker="anushka")

# ElevenLabs (highest quality, voice cloning)
from voicepipe.providers.tts.elevenlabs import ElevenLabsTTS
tts = ElevenLabsTTS(api_key="...", voice_id="21m0...", model="eleven_turbo_v2_5")

# Deepgram Aura (pairs with Deepgram STT, cheapest streaming)
from voicepipe.providers.tts.deepgram_tts import DeepgramTTS
tts = DeepgramTTS(api_key="...", model="aura-asteria-en")

# Azure (enterprise, 140+ languages, on-prem)
from voicepipe.providers.tts.azure_tts import AzureTTS
tts = AzureTTS(subscription_key="...", voice="hi-IN-MadhurNeural")
```

---

## Pipeline Configuration

```python
from voicepipe import PipelineConfig

config = PipelineConfig(
    # What the agent does
    system_prompt="You are Maya, a customer support agent...",

    # Language (affects STT language + TTS provider routing)
    language="hi",

    # Interruption handling
    allow_interruptions=True,
    interrupt_silence_ms=400,      # silence before registering an interrupt
    interrupt_min_words=2,         # min words before allowing interrupt

    # Endpointing
    min_endpointing_delay_ms=300,  # min silence before ending user's turn

    # LLM parameters
    llm_temperature=0.6,
    llm_max_tokens=80,             # keep short for voice

    # Session identity
    session_id="custom-session-id",  # auto-generated if omitted
)
```

---

## Events & Callbacks

VoicePipe emits events at each pipeline stage. Register handlers with `on_event()`.

```python
from voicepipe import (
    TranscriptEvent,    # User speech transcribed
    AgentTextEvent,     # Agent generated text (streamed)
    AgentAudioEvent,    # Agent audio chunk ready
    TurnCompleteEvent,  # Full turn finished (latency + cost)
    ErrorEvent,         # Something went wrong
)

async def my_handler(event):
    if isinstance(event, TranscriptEvent):
        print(f"[{'final' if event.is_final else 'interim'}] {event.text}")

    elif isinstance(event, AgentTextEvent) and event.is_complete:
        print(f"Agent said: {event.text}")

    elif isinstance(event, TurnCompleteEvent):
        turn = event.turn
        print(f"Turn {turn.number}: {turn.latency.total_ms:.0f}ms, ${turn.cost.total:.4f}")

    elif isinstance(event, ErrorEvent):
        print(f"Error in {event.stage}: {event.error}")

pipe.on_event(my_handler)
```

### Audio output

Register one or more audio sinks to receive PCM audio for playback:

```python
# Direct speaker output
pipe.on_audio(lambda chunk: speaker.write(chunk))

# Forward to WebSocket client
pipe.on_audio(lambda chunk: ws.send(base64.b64encode(chunk)))

# Record to file
pipe.on_audio(lambda chunk: wav_file.write(chunk))
```

---

## Language Support

VoicePipe supports 9 languages out of the box with automatic provider routing:

| Language | Code | STT | TTS (auto-selected) |
|----------|------|-----|---------------------|
| English | `en` | Deepgram | Cartesia Sonic-2 |
| Hindi | `hi` | Deepgram | Cartesia Multilingual |
| Tamil | `ta` | Deepgram | Sarvam Bulbul |
| Telugu | `te` | Deepgram | Sarvam Bulbul |
| Kannada | `kn` | Deepgram | Sarvam Bulbul |
| Malayalam | `ml` | Deepgram | Sarvam Bulbul |
| Bengali | `bn` | Deepgram | Sarvam Bulbul |
| Gujarati | `gu` | Deepgram | Sarvam Bulbul |
| Marathi | `mr` | Deepgram | Sarvam Bulbul |

### Adding custom languages

```python
from voicepipe.language import LanguageRouter, LanguageConfig

router = LanguageRouter()
router.add(LanguageConfig(
    name="Japanese", code="ja", deepgram_code="ja",
    tts_provider="azure",
    voice_label="Azure Nanami",
))
```

---

## Cost Tracking

Every turn tracks cost across all three providers:

```python
# After a session
summary = pipe.cost_summary
print(summary)
# {
#   "session_id": "abc-123",
#   "total_turns": 15,
#   "total_cost_usd": 0.0342,
#   "breakdown": {
#     "stt_usd": 0.0021,
#     "llm_usd": 0.0089,
#     "tts_usd": 0.0232
#   }
# }

# Per-turn via events
pipe.on_event(lambda e: (
    print(f"Turn cost: ${e.turn.cost.total:.4f}")
    if isinstance(e, TurnCompleteEvent) else None
))
```

---

## Latency Tracking

Every turn measures per-stage latency in milliseconds:

```python
summary = pipe.latency_summary
# {
#   "count": 15,
#   "total_p50_ms": 520.0,
#   "total_p95_ms": 680.0,
#   "llm_ttft_p50_ms": 140.0,
#   "tts_ttfb_p50_ms": 120.0,
#   "under_800ms_pct": 93.3
# }
```

### Per-turn breakdown

```python
turn.latency.to_dict()
# {
#   "vad_ms": 5.2,
#   "stt_final_ms": 12.1,
#   "llm_ttft_ms": 142.0,
#   "llm_full_ms": 320.0,
#   "tts_ttfb_ms": 118.0,
#   "total_ms": 498.0,
#   "under_800ms": true
# }
```

---

## Managed API Server

For SaaS deployment, VoicePipe includes a FastAPI server with multi-tenant support:

```bash
pip install voicepipe[all]

# Set provider keys
export DEEPGRAM_API_KEY=...
export GROQ_API_KEY=...
export CARTESIA_API_KEY=...
export VOICEPIPE_ADMIN_KEY=my-admin-key

# Start server
uvicorn voicepipe.api.server:app --host 0.0.0.0 --port 8080
```

### API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/v1/sessions` | Create a voice session |
| `GET` | `/v1/sessions/{id}` | Get session status |
| `GET` | `/v1/languages` | List supported languages |
| `GET` | `/v1/usage` | Get tenant usage |
| `WS` | `/v1/ws/{session_id}` | WebSocket audio stream |
| `POST` | `/v1/admin/tenants` | Create a tenant (admin) |
| `GET` | `/health` | Health check |

### Create a session

```bash
curl -X POST http://localhost:8080/v1/sessions \
  -H "X-API-Key: vp_xxxxx" \
  -H "Content-Type: application/json" \
  -d '{
    "system_prompt": "You are a customer support agent.",
    "language": "hi",
    "llm_provider": "groq",
    "tts_provider": "cartesia"
  }'
```

Response:
```json
{
  "session_id": "abc-123",
  "websocket_url": "ws://localhost:8080/v1/ws/abc-123",
  "expires_at": 1713456000,
  "providers": {"stt": "deepgram/nova-3", "llm": "groq/llama-3.3-70b", "tts": "cartesia"}
}
```

### WebSocket Protocol

```
Client → Server:
  {"type": "audio", "data": "<base64 PCM s16le>"}
  {"type": "config", "system_prompt": "..."}
  {"type": "say", "text": "..."}
  {"type": "ping"}

Server → Client:
  {"type": "transcript", "text": "...", "is_final": bool}
  {"type": "agent_text", "text": "...", "is_complete": bool}
  {"type": "agent_audio", "data": "<base64 PCM>", "sample_rate": 24000}
  {"type": "turn_complete", "turn": {...latency, cost, text...}}
  {"type": "error", "error": "...", "stage": "..."}
```

---

## Building Custom Providers

Implement any of the three base classes to add a new provider:

### Custom STT

```python
from voicepipe.providers.stt.base import STTProvider, STTEvent, STTEventType

class MySTT(STTProvider):
    async def connect(self) -> None: ...
    async def feed_audio(self, chunk: bytes) -> None: ...
    async def events(self) -> AsyncIterator[STTEvent]: ...
    async def close(self) -> None: ...

    @property
    def sample_rate(self) -> int: return 16000

    @property
    def name(self) -> str: return "my-stt"
```

### Custom LLM

```python
from voicepipe.providers.llm.base import LLMProvider, LLMChunk

class MyLLM(LLMProvider):
    async def stream(self, messages, *, temperature=0.6, max_tokens=80) -> AsyncIterator[LLMChunk]:
        yield LLMChunk(text="Hello!", finish_reason="stop", usage={...})

    @property
    def name(self) -> str: return "my-llm"

    @property
    def model_id(self) -> str: return "my-model-v1"

    def cost_per_token(self) -> tuple[float, float]: return (0.001, 0.002)
```

### Custom TTS

```python
from voicepipe.providers.tts.base import TTSProvider, TTSConfig

class MyTTS(TTSProvider):
    async def stream(self, text: str) -> AsyncIterator[bytes]:
        yield pcm_audio_bytes

    async def synthesize(self, text: str) -> bytes: ...

    @property
    def config(self) -> TTSConfig: return TTSConfig(sample_rate=24000)

    @property
    def name(self) -> str: return "my-tts"

    def cost_per_character(self) -> float: return 0.0001
```

---

## Deployment

### Recommended Stack (sub-800ms)

```
STT:  Deepgram Nova-3       → ~80ms finalization
LLM:  Groq Llama-3.3-70B    → ~100-200ms TTFT
TTS:  Cartesia Sonic-2      → ~100-150ms TTFB
────────────────────────────
Total: ~280-430ms controllable + ~360ms fixed overhead
     = ~520-790ms end-to-end ✅
```

### Budget Stack ($0.005/min)

```
STT:  Deepgram Nova-3       → $0.0043/min
LLM:  Groq Llama-3.1-8B     → $0.0001/min
TTS:  Deepgram Aura         → $0.0005/min
────────────────────────────
Total: ~$0.005/min
```

### Premium Stack (highest quality)

```
STT:  Deepgram Nova-3       → best accuracy
LLM:  Anthropic Claude      → best reasoning
TTS:  ElevenLabs            → best voice quality
────────────────────────────
Note: latency will be 1-2s, but quality is maximum
```

---

## Provider Comparison

### Speed Ranking (TTFT/TTFB)

```
LLM:  Cerebras (~70ms) > Groq (~150ms) > Together (~300ms) > OpenAI (~450ms) > Anthropic (~600ms)
TTS:  Cartesia (~120ms) > Deepgram (~180ms) > PlayHT (~250ms) > ElevenLabs (~300ms) > Azure (~350ms)
STT:  Deepgram (~80ms) > AssemblyAI (~100ms) > Azure (~150ms) > Whisper (~500ms)
```

### Cost Ranking (cheapest first)

```
LLM:  Groq 8B ($0.05/M) > Cerebras 8B ($0.10/M) > OpenAI mini ($0.15/M) > Together ($0.88/M)
TTS:  Sarvam ($0.36/M chars) > Deepgram ($13.5/M) > Azure ($16/M) > PlayHT ($50/M) > Cartesia ($85/M)
STT:  Deepgram ($0.0043/min) > Whisper ($0.006/min) > AssemblyAI ($0.0108/min)
```

---

## API Reference

### Core Classes

| Class | Module | Description |
|-------|--------|-------------|
| `VoicePipeline` | `voicepipe.core.pipeline` | Main orchestrator |
| `PipelineConfig` | `voicepipe.core.pipeline` | Pipeline configuration |
| `Turn` | `voicepipe.core.turn` | Turn data model |
| `TurnCost` | `voicepipe.core.turn` | Per-turn cost breakdown |
| `LatencyBreakdown` | `voicepipe.core.turn` | Per-turn latency breakdown |
| `SessionCost` | `voicepipe.core.cost` | Session cost accumulator |
| `LatencyStats` | `voicepipe.core.latency` | Latency statistics |
| `LatencyTimer` | `voicepipe.core.latency` | Per-turn timing utility |
| `LanguageRouter` | `voicepipe.language.router` | Language → provider mapping |

### VoicePipeline Methods

| Method | Description |
|--------|-------------|
| `on_event(callback)` | Register event callback |
| `on_audio(sink)` | Register audio output sink |
| `start()` | Connect providers and begin listening |
| `stop()` | Shut down gracefully |
| `feed_audio(chunk)` | Push microphone audio into pipeline |
| `say(text)` | Speak a prewritten line (bypass LLM) |
| `update_system_prompt(text)` | Change agent behavior mid-session |
| `clear_history()` | Reset conversation context |

### Properties

| Property | Type | Description |
|----------|------|-------------|
| `session_id` | `str` | Unique session identifier |
| `turn_count` | `int` | Number of completed turns |
| `cost_summary` | `dict` | Aggregated cost breakdown |
| `latency_summary` | `dict` | Latency percentiles |
| `history` | `list[dict]` | Conversation message history |

---

## Phase 2 — Production SaaS Infrastructure

Phase 2 adds everything needed to run VoicePipe as a multi-tenant SaaS:

### Database (PostgreSQL / SQLite)

```bash
pip install voicepipe[server-pro]
export DATABASE_URL=postgresql://user:pass@localhost:5432/voicepipe
```

**Tables:**

| Table | Purpose |
|-------|---------|
| `tenants` | Customer organizations, plans, webhook config |
| `api_keys` | Multiple keys per tenant, rotation support |
| `sessions` | Voice sessions with config snapshots and metrics |
| `turns` | Per-turn transcript, latency, cost, token usage |
| `usage_records` | Monthly billing aggregates per tenant |
| `webhook_deliveries` | Delivery log with retry tracking |

Auto-creates tables on startup. Supports SQLite for development,
PostgreSQL for production (set `DATABASE_URL`).

### Repository Layer

All database access goes through `voicepipe.db.repository`:

```python
from voicepipe.db.engine import get_db
from voicepipe.db import repository as repo

async with get_db() as db:
    # Create a tenant
    tenant, api_key = await repo.create_tenant(db, "Acme Corp", "admin@acme.com", plan="pro")

    # Authenticate
    tenant = await repo.get_tenant_by_api_key(db, "vp_xxxxx")

    # Create session
    session = await repo.create_session(db, tenant.id, language="hi", system_prompt="...")

    # Record a turn
    await repo.record_turn(db, session.id, turn_number=1, user_text="...", agent_text="...",
                           latency={"total_ms": 520}, cost_llm=0.001, cost_tts=0.002)

    # Track usage
    await repo.increment_usage(db, tenant.id, minutes=1.5, cost_usd=0.01, turns=3)

    # Get usage history
    history = await repo.get_usage_history(db, tenant.id, months=6)
```

### Webhook Delivery

VoicePipe delivers events to customer webhook URLs with:
- HMAC-SHA256 payload signing
- Automatic retry (10s, 30s, 90s, 300s delays)
- Delivery logging to database
- Configurable per-tenant

**Event types:**
- `turn.complete` — after each conversational turn
- `session.ended` — when a session closes

**Webhook payload format:**
```json
{
  "event": "turn.complete",
  "event_id": "uuid",
  "timestamp": 1713456000,
  "session_id": "session-uuid",
  "data": {
    "turn": 3,
    "user_text": "...",
    "agent_text": "...",
    "latency": {"total_ms": 520, "llm_ttft_ms": 140, "tts_ttfb_ms": 118},
    "cost": {"stt_usd": 0.0001, "llm_usd": 0.0008, "tts_usd": 0.002, "total_usd": 0.0029}
  }
}
```

**Signature verification (customer side):**
```python
import hmac, hashlib

def verify_webhook(payload_body, signature_header, secret):
    event_id = headers["X-VoicePipe-Event-ID"]
    timestamp = headers["X-VoicePipe-Timestamp"]
    msg = f"{event_id}.{timestamp}.{payload_body}"
    expected = hmac.new(secret.encode(), msg.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(f"sha256={expected}", signature_header)
```

### Dashboard API

Mount at `/v1/dashboard/` — provides analytics for a customer-facing dashboard:

| Endpoint | Description |
|----------|-------------|
| `GET /overview` | Total sessions, cost, latency, usage |
| `GET /sessions` | Paginated session list with filters |
| `GET /sessions/{id}` | Full session detail with all turns |
| `GET /usage` | Monthly usage history (6 months) |
| `GET /settings` | Tenant config (plan, webhook, limits) |
| `PATCH /settings` | Update webhook URL/secret |
| `POST /api-keys/rotate` | Rotate API key |

### Production Server (v2)

```bash
# Start the full production server
uvicorn voicepipe.api.server_v2:app --host 0.0.0.0 --port 8080

# With auto-reload for development
uvicorn voicepipe.api.server_v2:app --reload
```

Features over v1:
- PostgreSQL persistence for all sessions, turns, usage
- Webhook delivery with retry + signing
- Dashboard analytics API
- Per-tenant usage tracking and billing
- API key rotation
- Admin endpoints for tenant management

### Environment Variables (Production)

```bash
# Required — provider keys
DEEPGRAM_API_KEY=
GROQ_API_KEY=
CARTESIA_API_KEY=

# Optional — additional providers
SARVAM_API_KEY=
ANTHROPIC_API_KEY=
ELEVENLABS_API_KEY=
CEREBRAS_API_KEY=
TOGETHER_API_KEY=
OPENAI_API_KEY=

# Database
DATABASE_URL=postgresql://user:pass@localhost:5432/voicepipe
DB_POOL_SIZE=10
DB_MAX_OVERFLOW=20

# Server
API_HOST=api.voicepipe.io
USE_TLS=1
ALLOWED_ORIGINS=https://dashboard.voicepipe.io
VOICEPIPE_ADMIN_KEY=your-admin-secret
```
