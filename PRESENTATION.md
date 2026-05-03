# Presentation Script — Sub-800ms Multilingual AI Interview Agent
## TVK Agathon — 3-Person Team Presentation

**Total time: ~12-15 minutes**
**Slide count: ~18-20 slides**

---

## SPEAKER ASSIGNMENTS

| Speaker | Covers | Duration |
|---------|--------|----------|
| **Speaker 1** | The Problem + Architecture + Latency Proof | ~5 min |
| **Speaker 2** | Indian Language Support + Cost Efficiency + Live Demo | ~5 min |
| **Speaker 3** | Full Product Vision (Aural Platform) + Business Case + Closing | ~4 min |

---

## SPEAKER 1 — The Problem & The Engine

### Slide 1: Title

**Title:** Sub-800ms Multilingual AI Interview Agent
**Subtitle:** Real-time voice AI that feels like talking to a human — in 9 Indian languages
**Team name, hackathon name, date**

**Say:**
> "Good [morning/afternoon]. We built a voice AI agent that conducts technical interviews in Indian languages — and responds in under 800 milliseconds. That's faster than a human interviewer's typical pause. Let me explain why that number matters."

---

### Slide 2: The Problem — Why Latency Kills Voice AI

**Visual:** A timeline showing sequential pipeline vs streaming pipeline

**Say:**
> "Every voice AI product you've used — Alexa, Siri, Google Assistant — has a dirty secret. The pipeline is sequential. Record the user. Wait. Transcribe. Wait. Think. Wait. Generate speech. Wait. Play it back. That gives you 2 to 4 seconds of dead air per turn.
>
> Human conversation tolerates about one second of silence. Beyond that, the candidate in an interview repeats themselves, loses their train of thought, and the conversation collapses. Nobody wants to be interviewed by a robot that pauses for 3 seconds after everything you say.
>
> Our target was 800 milliseconds end-to-end — from the moment you stop speaking to the moment you hear the first word of the response. That's the threshold where it stops feeling like a machine and starts feeling like a person."

---

### Slide 3: The Architecture — Four Parallel Streams

**Visual:** The streaming pipeline diagram

```
Mic (16kHz) ──stream──> Deepgram Nova-3 ──stream──> Groq Llama-3.3-70B ──stream──> Cartesia/Sarvam ──stream──> Speaker
              WebSocket    STT + VAD           HTTP      LLM (LPU)            HTTP      TTS               PCM
              persistent   ~200ms              streaming  ~170ms TTFT         streaming  ~150ms TTFB       instant
```

**Say:**
> "The trick is not faster components — it's refusing to ever wait. Our pipeline has four stages running in parallel. Every stage starts the moment the previous one has its first usable byte — not when it finishes.
>
> Deepgram streams the transcript word by word over a persistent WebSocket. The moment it says 'the candidate stopped speaking,' we fire the transcript to Groq's LPU, which starts generating tokens in 170 milliseconds. We don't even wait for the full LLM response — we send the completed text to Cartesia, which starts generating audio in 150 milliseconds. And we don't download-then-play. The first PCM byte goes directly to your speaker.
>
> The result: zero gap time between stages. The total is the sum of individual latencies, not a sequential chain."

---

### Slide 4: Latency Budget — Where Every Millisecond Goes

**Visual:** Stacked bar chart showing the budget

| Stage | Budget |
|---|---:|
| VAD + Endpointing | 200 ms |
| Groq LLM TTFT | 170 ms |
| Cartesia TTS TTFB | 150 ms |
| Network + Playback | 50 ms |
| **Total** | **~520-650 ms** |

**Say:**
> "We designed a strict latency budget. VAD and endpointing — deciding that the candidate has finished speaking — takes about 200 milliseconds. Groq's Language Processing Units give us time-to-first-token under 170 milliseconds — that's 4 to 5 times faster than GPU-hosted alternatives. Cartesia's TTS delivers the first audio byte in 150 milliseconds. Total: 520 to 650 milliseconds on a good turn."

---

### Slide 5: The Proof — Measured, Not Theoretical

**Visual:** The actual measurement table from a live session

| Turn | What candidate said | Total Latency | Verdict |
|---|---|---:|---|
| 1 | "Yeah, hello. My day is going good." | 443 ms | Under 800 |
| 2 | "follows LIFO" | 337 ms | Under 800 |
| 3 | "Sorry, I'm not sure about that." | 390 ms | Under 800 |
| ... | ... | ... | ... |
| **Mean** | | **510 ms** | **All under 800** |

**Say:**
> "This is not theoretical. These are real measurements from a live session on a consumer laptop on a home internet connection from India. 10 consecutive turns. Mean latency: 510 milliseconds. Maximum: 732 milliseconds. Every single turn under 800.
>
> The key metric — 'speech-end to first audio' — is measured at the exact moment the first PCM sample hits the speaker. Not when the download finishes, not when the buffer fills. The moment you would actually *hear* Alex start talking."

---

### Slide 6: The Interview State Machine

**Visual:** FSM diagram showing 6 stages

```
RAPPORT ──> RESUME DEEP DIVE ──> TECHNICAL ──> BEHAVIORAL ──> Q&A ──> WRAP UP
```

**Say:**
> "Alex doesn't just talk fast — Alex conducts a structured interview. There are six stages, each with a focused system prompt. The LLM decides when to advance by calling a tool function. This keeps the context window small — roughly 200 tokens of system prompt plus the last few turns — which directly reduces generation time.
>
> Each answer is evaluated in the background by Claude Sonnet on a four-dimension rubric: communication clarity, technical accuracy, depth of reasoning, and ownership. This evaluation runs on a separate async task — it never adds a single millisecond to the voice loop."

---

## SPEAKER 2 — Indian Languages + Cost + Demo

### Slide 7: The Real Challenge — Indian Languages

**Visual:** Map of India with 9 language labels

**Say:**
> "Sub-800 milliseconds in English is impressive. But the problem statement says *Indian languages*. And that changes everything.
>
> India has 22 scheduled languages, hundreds of millions of people who prefer to interview in their mother tongue. Hindi, Tamil, Telugu, Kannada, Malayalam, Bengali, Gujarati, Marathi — each with its own script, phonetics, and code-switching patterns with English.
>
> We support 9 languages today. Here's how we did it."

---

### Slide 8: Multilingual Pipeline — Provider Routing

**Visual:** Decision tree showing provider selection

```
Language selected
    ├── English  ──> Deepgram (STT) + Groq 70B (LLM) + Cartesia Sonic-2 (TTS)    ~500ms
    ├── Hindi    ──> Deepgram (STT) + Groq 70B (LLM) + Cartesia Multilingual (TTS) ~500ms
    └── Tamil/Telugu/Kannada/...
                 ──> Deepgram (STT) + Groq 70B (LLM) + Sarvam AI Bulbul (TTS)     ~1100ms
```

**Say:**
> "We built a provider routing system. Each language gets the best available provider for each pipeline stage.
>
> For STT, Deepgram Nova-3 handles all 9 languages with the same persistent WebSocket — no code change needed.
>
> For the LLM, Groq's Llama 3.3 70B on their LPU hardware handles multilingual generation. The system prompt instructs Alex to respond in the candidate's language, and to handle code-switching naturally — because in Indian tech interviews, people constantly mix English technical terms with their native language. That's normal, and Alex handles it.
>
> For TTS, we route based on provider availability. English and Hindi go through Cartesia — 150 milliseconds. For Tamil, Telugu, and the other Indian languages, we use Sarvam AI's Bulbul model — purpose-built for Indian languages with native voices. Sarvam's latency is higher — around 600 to 1000 milliseconds — but the voice quality and pronunciation accuracy is significantly better than any English-first TTS trying to speak Tamil."

---

### Slide 9: Code-Switching — The Real-World Challenge

**Visual:** Example transcript showing Hindi-English mix

```
Candidate: "Maine database queries ko optimize kiya jisse load time 40% kam ho gaya."
Alex:      "40% kaafi impressive hai — kya caching strategy use ki thi?"
```

**Say:**
> "Real Indian tech interviews are not purely in one language. A candidate interviewing in Hindi will say 'database queries,' 'optimize,' 'load time' in English and connect them with Hindi grammar. Our system handles this at every layer:
>
> Deepgram transcribes both languages within the same stream. The LLM is instructed to match the candidate's code-switching style — don't force pure Hindi, don't force pure English. And the TTS pronounces English technical terms with English phonetics even within a Hindi sentence."

---

### Slide 10: Cost Efficiency — Pennies Per Interview

**Visual:** Cost breakdown table

| Component | Provider | Cost per 30-turn Interview |
|---|---|---:|
| STT | Deepgram Nova-3 | $0.11 |
| LLM | Groq Llama-3.3-70B | < $0.01 |
| TTS | Cartesia / Sarvam | $0.10 - $0.26 |
| Evaluation | Claude Sonnet | $0.13 |
| Summary | Claude Opus | $0.14 |
| **Total** | | **~$0.50 - $0.65** |

**Say:**
> "A full 30-minute technical interview costs about 50 to 65 cents. Compare that to the cost of a human interviewer's time — a senior engineer spending 45 minutes on an interview, including prep and debrief, costs the company $75 to $150 in loaded salary.
>
> We built per-turn cost tracking into the system. Every API call — tokens consumed, characters synthesized, audio seconds transcribed — is logged to the database. At the end of a session, we know exactly what it cost. This matters when you're running thousands of interviews a month."

---

### Slide 11: Live Demo

**Say:**
> "Let me show you this working. I'm going to start the agent in Tamil and have a short conversation."

**[Run: `py live_demo.py --language ta`]**

*Talk for 3-4 turns. Let the latency table speak for itself.*

**After demo:**
> "You saw the latency breakdown printing after every turn. You saw Alex responding in Tamil with a native voice. And you saw the cost summary at the end."

---

## SPEAKER 3 — The Full Product + Business Case

### Slide 12: Beyond the Prototype — The Full Platform

**Visual:** Screenshot of the Aural platform dashboard

**Say:**
> "What you just saw is the engine. But an engine without a car doesn't get you anywhere. So we built the car.
>
> Aural is a complete AI-driven interview platform — the kind of product that companies like JPMorgan Chase are already adopting. Let me walk you through how a company would actually use this."

---

### Slide 13: How It Works — Company Side

**Visual:** 4-step flow diagram

```
1. DESIGN                    2. INVITE                    3. CONDUCT                    4. HIRE
   Company creates              Share links                  AI agent runs               Company gets
   interview template           to candidates                the interview               scored report
   (AI-generated or manual)     (email / public link)        (voice / chat / video)      with recommendation
```

**Say:**
> "Step one: a company designs the interview. They can describe what they want in plain English — 'I need a 30-minute backend engineering interview covering system design and Python' — and the AI generates the complete interview structure. Questions, assessment criteria, follow-up prompts, everything.
>
> Step two: they add candidates — one by one, bulk import from Excel, or upload resumes that get auto-parsed by AI.
>
> Step three: the candidate receives a link, joins from their browser, and the AI agent — our sub-800ms engine — conducts the interview. Voice, chat, or hybrid. In their preferred language.
>
> Step four: the company gets a structured report. Per-question scores, strengths, concerns, an overall hire/no-hire recommendation backed by specific moments from the interview."

---

### Slide 14: Platform Features — Deep Dive

**Visual:** Feature grid with icons

| Feature | What It Does |
|---|---|
| **AI Interview Generation** | Describe the role → get a complete interview |
| **Multi-Modal** | Voice + Chat + Video + Code Editor + Whiteboard |
| **Anti-Cheating** | Tab monitoring, paste blocking, multi-screen detection |
| **Resume Parsing** | Upload PDF → auto-extract candidate info |
| **Real-Time Evaluation** | Every answer scored on a rubric, live |
| **Post-Interview Reports** | Strengths, concerns, hire recommendation |
| **Team Collaboration** | Organizations, projects, RBAC roles |
| **9 Indian Languages** | Hindi, Tamil, Telugu, Kannada, Malayalam, Bengali, Gujarati, Marathi |
| **Cost Tracking** | Per-interview cost visibility |
| **Session Recording** | Full audio recording to S3 |

**Say:**
> "This isn't a toy. It's a production-ready platform. Companies can organize interviews into projects, assign team members with role-based access, track costs, and review recorded sessions. Candidates get anti-cheating protection — the system monitors for tab switches, paste attempts, and multi-monitor setups.
>
> For technical interviews, there's a built-in code editor with syntax highlighting, and a whiteboard for system design questions. The AI adapts its follow-up depth based on the candidate's responses."

---

### Slide 15: The Open Service Vision

**Visual:** Architecture diagram showing the voice engine as an independent service

```
┌─────────────────────────────────────────────────┐
│              aural-voice-engine                  │
│         (pip install aural-voice)                │
│                                                  │
│   from aural import VoiceInterviewer             │
│                                                  │
│   agent = VoiceInterviewer(                      │
│       language="ta",                             │
│       on_answer=my_callback,                     │
│   )                                              │
│   await agent.start(room_url, token)             │
└─────────────────────────────────────────────────┘
         │                    │
    Used by Aural        Used by anyone
    platform              (open package)
```

**Say:**
> "The voice engine we built is not locked into our platform. We're designing it as an open, importable package. Any developer should be able to `pip install` our engine and have a sub-800ms multilingual voice agent in their application.
>
> The interview platform uses it. But so could a customer support system, a language learning app, or a healthcare triage bot. The engine is provider-agnostic — swap Groq for any OpenAI-compatible LLM, swap Cartesia for any TTS, swap Deepgram for any STT. The streaming architecture stays the same."

---

### Slide 16: Why This Matters — The Market

**Visual:** Market stats and logos

**Say:**
> "This isn't hypothetical demand. JPMorgan Chase announced AI-driven interviews in 2025. HireVue processes 30 million video interviews a year. Mercor raised $100 million to build AI-first hiring. The AI recruitment market is projected to reach $1.2 billion by 2028.
>
> But none of them solve the Indian language problem. India produces 1.5 million engineering graduates every year. Companies like TCS, Infosys, and Wipro conduct hundreds of thousands of campus interviews annually — many in regional languages. That's our wedge."

---

### Slide 17: Technical Differentiators — Why Us

**Visual:** Comparison table

| | Traditional Voice AI | Our Engine |
|---|---|---|
| **Latency** | 2-4 seconds | < 800 ms |
| **Architecture** | Sequential | Fully streaming |
| **Indian Languages** | English only or poor quality | 9 languages, native voices |
| **TTS Provider** | Single provider | Smart routing (Cartesia + Sarvam) |
| **Cost per Interview** | $2-5 (cloud GPU) | ~$0.60 (commodity APIs) |
| **Evaluation** | Post-hoc | Real-time async |
| **Open** | Proprietary | Packageable engine |

**Say:**
> "Three things set us apart. One: the streaming architecture that gets us under 800 milliseconds without custom model hosting. Two: native Indian language support with smart provider routing — Cartesia for speed where available, Sarvam for accuracy where needed. Three: it's designed as an open engine, not a closed product."

---

### Slide 18: What We Built — Summary

**Visual:** Clean summary slide

**Say:**
> "To summarize what we've delivered:
>
> A **voice engine** that responds in under 800 milliseconds in English and Hindi, with native Indian language support for 7 more languages via Sarvam AI.
>
> A **structured interview agent** with a 6-stage state machine, real-time evaluation, and post-interview hire recommendations.
>
> A **full platform** where companies can design interviews, invite candidates, conduct AI-driven sessions, and receive scored reports.
>
> A **cost tracking system** that shows exactly what each interview costs — roughly 60 cents.
>
> And a **benchmark harness** that proves every latency claim with real measurements against real APIs, not simulations."

---

### Slide 19: Call to Action / Closing

**Say:**
> "We're not just showing you that we met the 800-millisecond target. We're showing you what becomes possible when you do. When voice AI is fast enough to feel human, in the languages people actually speak, at a cost of 60 cents per interview — you can automate the first round of every hiring pipeline in India.
>
> That's what we built. Thank you."

---

## APPENDIX — Likely Judge Questions & Answers

### Q: "How do you handle when the candidate and Alex talk at the same time?"
> "In the LiveKit production agent, barge-in is built in. If the candidate starts speaking while Alex is talking, Alex stops within 400 milliseconds and 2 words. The terminal demo doesn't have this — it mutes the mic during playback to keep the demo simple."

### Q: "What happens if Groq or Cartesia goes down?"
> "Currently, a provider failure means that turn fails silently. For production, we'd add a fallback chain — Groq → OpenAI, Cartesia → Sarvam → Edge TTS. The architecture supports it because the TTS routing is already provider-aware."

### Q: "Why not use a single model for everything?"
> "Because no single provider is best at everything. Groq is the fastest LLM inference. Cartesia is the fastest TTS for English. Sarvam is the best TTS for Indian languages. Our routing layer picks the best tool for each job."

### Q: "How accurate is the evaluation?"
> "Each answer is graded by Claude Sonnet on a rubric. The final summary is generated by Claude Opus. We don't claim it replaces human judgment — we claim it gives a structured, consistent first-pass that a human reviewer can validate in 2 minutes instead of re-watching a 30-minute interview."

### Q: "What about data privacy? Interview recordings?"
> "Recordings are optional — only stored if S3 is configured. All data stays in the company's own database (SQLite locally, Supabase in the platform). No candidate data is sent to any third party beyond the API calls needed for STT/LLM/TTS, which are transient."

### Q: "Why is Tamil/Telugu TTS slower than English?"
> "Cartesia doesn't support those languages on our current plan. We route to Sarvam AI, which is batch-only (no streaming). When Sarvam adds streaming support — or when Cartesia enables Indian languages on their platform — our architecture automatically gets faster because the routing layer already handles it. The code doesn't need to change, just the provider config."

### Q: "Can this scale to thousands of concurrent interviews?"
> "The voice engine runs one session per process. For scale, you'd run multiple agent workers behind LiveKit's job dispatch system — it handles load balancing natively. The database would need to move from SQLite to Postgres, which the Aural platform already uses via Supabase."

### Q: "What's the competitive advantage over HireVue?"
> "Three things: Indian language support, sub-second latency for natural conversation, and open-source engine. HireVue is English-first, has noticeable AI lag, and is a closed platform. We're building for the Indian market specifically."
