"""
API client example — shows how a customer integrates via the managed API.

This demonstrates the end-user experience: create a session via REST,
connect via WebSocket, send audio, receive transcripts + audio back.

Usage:
    pip install websockets httpx
    python api_client.py --api-key vp_xxxxx
"""
import argparse
import asyncio
import base64
import json

import httpx
import sounddevice as sd
import websockets

SR_IN = 16000
SR_OUT = 24000


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-key", required=True, help="VoicePipe API key")
    ap.add_argument("--host", default="localhost:8080")
    ap.add_argument("--language", default="en")
    args = ap.parse_args()

    scheme_http = "http"
    scheme_ws = "ws"

    # ── 1. Create a session via REST ────────────────────────────────
    async with httpx.AsyncClient() as http:
        resp = await http.post(
            f"{scheme_http}://{args.host}/v1/sessions",
            json={
                "system_prompt": "You are a helpful voice assistant. Keep responses under 25 words.",
                "language": args.language,
            },
            headers={"X-API-Key": args.api_key},
        )
        resp.raise_for_status()
        session = resp.json()

    session_id = session["session_id"]
    ws_url = session["websocket_url"]
    print(f"Session created: {session_id}")
    print(f"WebSocket URL: {ws_url}")

    # ── 2. Connect via WebSocket ────────────────────────────────────
    async with websockets.connect(ws_url) as ws:
        # Authenticate
        await ws.send(json.dumps({
            "api_key": args.api_key,
            "config": {
                "system_prompt": "You are a helpful voice assistant. Keep responses under 25 words.",
                "language": args.language,
            },
        }))

        # Wait for session_started
        init = json.loads(await ws.recv())
        print(f"Connected: {init}")

        # ── Audio output ────────────────────────────────────────────
        out = sd.RawOutputStream(samplerate=SR_OUT, channels=1, dtype="int16")
        out.start()

        # ── Receive events in background ────────────────────────────
        async def receive_loop():
            async for msg in ws:
                data = json.loads(msg)
                if data["type"] == "agent_audio":
                    audio = base64.b64decode(data["data"])
                    out.write(audio)
                elif data["type"] == "transcript":
                    if data["is_final"]:
                        print(f"  you: {data['text']}")
                elif data["type"] == "agent_text" and data.get("is_complete"):
                    print(f"  agent: {data['text']}")
                elif data["type"] == "turn_complete":
                    turn = data["turn"]
                    print(f"  [latency={turn['latency']['total_ms']:.0f}ms "
                          f"cost=${turn['cost']['total_usd']:.4f}]")

        recv_task = asyncio.create_task(receive_loop())

        # ── Send audio from microphone ──────────────────────────────
        loop = asyncio.get_event_loop()
        mic_q: asyncio.Queue[bytes] = asyncio.Queue()

        def mic_cb(indata, *_):
            try:
                loop.call_soon_threadsafe(mic_q.put_nowait, bytes(indata))
            except RuntimeError:
                pass

        inp = sd.RawInputStream(
            samplerate=SR_IN, channels=1, dtype="int16",
            blocksize=int(SR_IN * 0.05), callback=mic_cb,
        )

        print("\nStreaming audio. Speak into your mic. Ctrl+C to quit.\n")
        inp.start()

        try:
            while True:
                chunk = await mic_q.get()
                b64 = base64.b64encode(chunk).decode()
                await ws.send(json.dumps({"type": "audio", "data": b64}))
        except (KeyboardInterrupt, asyncio.CancelledError):
            pass
        finally:
            inp.stop(); inp.close()
            out.stop(); out.close()
            recv_task.cancel()
            print("\nDone.")


if __name__ == "__main__":
    asyncio.run(main())
