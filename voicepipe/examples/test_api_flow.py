"""
Complete API flow test — demonstrates how a CUSTOMER uses VoicePipe.

The customer only needs ONE thing: their VoicePipe API key (vp_xxx).
They never touch Deepgram, Groq, or Cartesia — that's all on our side.

Run: py voicepipe/examples/test_api_flow.py
"""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
import httpx

API = "http://localhost:8080"
G = "\033[92m"; C = "\033[96m"; Y = "\033[93m"; B = "\033[1m"; D = "\033[90m"; E = "\033[0m"


async def main():
    async with httpx.AsyncClient(timeout=30) as http:

        # ── 1. Customer signs up ────────────────────────────────────
        print(f"{B}=== STEP 1: Customer signs up ==={E}")
        r = await http.post(f"{API}/v1/auth/signup", json={
            "name": "Acme Corp",
            "email": f"demo-{os.urandom(4).hex()}@acme.com",
            "password": "securepass123",
        })
        auth = r.json()
        token = auth["token"]
        print(f"  Account: {auth['name']} ({auth['email']})")
        print(f"  Plan: {auth['plan']} (100 free minutes/month)")
        headers = {"Authorization": f"Bearer {token}"}

        # ── 2. Customer generates API key ───────────────────────────
        print(f"\n{B}=== STEP 2: Generate API key from dashboard ==={E}")
        r = await http.post(f"{API}/v1/auth/keys", headers=headers, json={"label": "production"})
        api_key = r.json()["api_key"]
        print(f"  API Key: {api_key[:30]}...")
        print(f"  {D}This is the ONLY key the customer needs.{E}")
        print(f"  {D}No Deepgram key. No Groq key. No Cartesia key.{E}")

        # ── 3. Customer creates a voice session (ONE API call) ──────
        print(f"\n{B}=== STEP 3: Create voice session ==={E}")
        print(f"  {D}Customer sends:{E}")
        print(f"""  {C}curl -X POST https://api.voicepipe.io/v1/sessions \\
    -H "X-API-Key: {api_key[:15]}..." \\
    -d '{{"system_prompt": "You are Maya...", "language": "hi"}}'{E}
""")
        r = await http.post(f"{API}/v1/sessions",
            headers={"X-API-Key": api_key},
            json={
                "system_prompt": "You are Maya, a support agent for Acme Electronics.",
                "language": "hi",
            },
        )
        session = r.json()
        print(f"  Response:")
        print(f"    session_id: {session['session_id']}")
        print(f"    websocket_url: {session['websocket_url']}")
        print(f"    providers: {json.dumps(session['providers'])}")
        print(f"\n  {D}Customer doesn't choose providers. We pick the fastest ones.{E}")
        print(f"  {D}They just say what language and what the agent should do.{E}")

        # ── 4. What happens on OUR side (invisible to customer) ─────
        print(f"\n{B}=== What happens on OUR side (customer never sees this) ==={E}")
        print(f"""
  {Y}VoicePipe server receives the request and:
  1. Authenticates the API key (vp_xxx -> tenant lookup)
  2. Checks plan limits (minutes remaining, concurrent sessions)
  3. Auto-selects optimal providers for the language:
     - Hindi -> Deepgram Nova-3 (STT) + Groq Llama-3.3 (LLM) + Cartesia (TTS)
     - Tamil -> Deepgram Nova-3 (STT) + Groq Llama-3.3 (LLM) + Sarvam (TTS)
  4. Uses OUR Deepgram/Groq/Cartesia API keys (from server .env)
  5. Creates the pipeline and WebSocket endpoint
  6. Tracks usage against the customer's plan{E}
""")

        # ── 5. Customer's frontend code ─────────────────────────────
        print(f"{B}=== STEP 4: Customer's integration code ==={E}")
        print(f"""
  {C}// This is ALL the customer writes. No AI/ML knowledge needed.

  // 1. Create session
  const res = await fetch('https://api.voicepipe.io/v1/sessions', {{
    method: 'POST',
    headers: {{
      'X-API-Key': '{api_key[:15]}...',    // their only key
      'Content-Type': 'application/json',
    }},
    body: JSON.stringify({{
      system_prompt: 'You are Maya, a support agent...',
      language: 'hi',
    }}),
  }});
  const {{ websocket_url }} = await res.json();

  // 2. Connect and stream audio
  const ws = new WebSocket(websocket_url);
  ws.onopen = () => ws.send(JSON.stringify({{
    api_key: '{api_key[:15]}...',
    config: {{ system_prompt: '...', language: 'hi' }}
  }}));

  // 3. Send mic audio -> receive agent audio
  // That's it. VoicePipe handles STT, LLM, TTS, latency, everything.{E}
""")

        # ── 6. Dashboard monitoring ─────────────────────────────────
        print(f"{B}=== STEP 5: Customer monitors from dashboard ==={E}")
        r = await http.get(f"{API}/v1/dashboard/overview", headers=headers)
        ov = r.json()
        print(f"  Sessions: {ov['total_sessions']}")
        print(f"  Minutes used: {ov['minutes_used']} / {ov['minutes_used'] + ov['minutes_remaining']}")
        print(f"  Cost so far: ${ov['total_cost_usd']:.4f}")
        print(f"  Plan: {ov['plan']}")

        # ── Summary ─────────────────────────────────────────────────
        print(f"""
{G}{B}{'='*60}
  CUSTOMER NEEDS:
    1. VoicePipe API key (vp_xxx)     -- that's it

  CUSTOMER DOES NOT NEED:
    - Deepgram API key                -- we handle STT
    - Groq API key                    -- we handle LLM
    - Cartesia API key                -- we handle TTS
    - Any AI/ML infrastructure        -- we handle everything
    - Provider selection              -- we auto-pick best

  JUST LIKE:
    - Stripe: customer has sk_xxx, doesn't need Visa/Mastercard keys
    - Twilio: customer has AC+token, doesn't need carrier agreements
    - SendGrid: customer has SG.xxx, doesn't need SMTP infrastructure
{'='*60}{E}""")


if __name__ == "__main__":
    asyncio.run(main())
