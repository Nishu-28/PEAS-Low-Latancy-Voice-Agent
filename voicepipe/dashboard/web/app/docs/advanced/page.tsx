"use client";
import DocsLayout from "@/components/DocsLayout";

export default function AdvancedDocs() {
  return (
    <DocsLayout>
      <h1>Advanced Integration</h1>
      <p>For developers building custom integrations without our SDK — direct REST API and WebSocket access.</p>
      <p style={{ color: "var(--yellow)", fontSize: 13 }}>Most users should use the <a href="/docs/sdks">SDKs</a> instead. This page is for custom clients, non-standard platforms, or embedded systems.</p>

      <h2>REST API — Create Session</h2>
      <p><code>POST /v1/sessions</code></p>
      <p>Creates a voice session and returns a WebSocket URL. Include your API key in the <code>X-API-Key</code> header.</p>

      <h3>Request</h3>
      <pre><code className="code-block">{`curl -X POST https://api.voicepipe.io/v1/sessions \\
  -H "X-API-Key: vp_your_key_here" \\
  -H "Content-Type: application/json" \\
  -d '{
    "system_prompt": "You are a support agent.",
    "language": "hi",
    "temperature": 0.6,
    "max_tokens": 80,
    "allow_interruptions": true
  }'`}</code></pre>

      <h3>Response</h3>
      <pre><code className="code-block">{`{
  "session_id": "762fdb2d-...",
  "websocket_url": "wss://api.voicepipe.io/v1/ws/762fdb2d-...",
  "expires_at": 1713456000,
  "language": "hi",
  "providers": {
    "stt": "deepgram/nova-3",
    "llm": "groq/llama-3.3-70b-versatile",
    "tts": "cartesia"
  }
}`}</code></pre>

      <h3>Error codes</h3>
      <table className="docs-table">
        <thead><tr><th>Status</th><th>Meaning</th></tr></thead>
        <tbody>
          <tr><td><code>401</code></td><td>Invalid API key</td></tr>
          <tr><td><code>402</code></td><td>Monthly usage limit reached</td></tr>
          <tr><td><code>429</code></td><td>Concurrent session limit reached</td></tr>
          <tr><td><code>400</code></td><td>Invalid language or parameters</td></tr>
        </tbody>
      </table>

      <h2>Other REST Endpoints</h2>
      <table className="docs-table">
        <thead><tr><th>Method</th><th>Endpoint</th><th>Auth</th><th>Description</th></tr></thead>
        <tbody>
          <tr><td>GET</td><td><code>/v1/languages</code></td><td>None</td><td>List supported languages</td></tr>
          <tr><td>GET</td><td><code>/health</code></td><td>None</td><td>Server health check</td></tr>
        </tbody>
      </table>

      <h2>WebSocket Protocol</h2>
      <p>After creating a session, connect to the <code>websocket_url</code> and send an auth handshake as the first message:</p>

      <h3>Auth handshake</h3>
      <pre><code className="code-block">{`{
  "api_key": "vp_your_key_here",
  "config": {
    "system_prompt": "You are a support agent.",
    "language": "hi"
  }
}`}</code></pre>

      <h3>Sending audio</h3>
      <p>Two options:</p>
      <ul>
        <li><strong>Binary frames (recommended)</strong> — raw PCM s16le at 16kHz, mono</li>
        <li><strong>JSON</strong> — <code>{"{ \"type\": \"audio\", \"data\": \"<base64 PCM>\" }"}</code></li>
      </ul>

      <h3>Receiving events</h3>
      <table className="docs-table">
        <thead><tr><th>Event</th><th>When</th><th>Key Fields</th></tr></thead>
        <tbody>
          <tr><td><code>session_started</code></td><td>After auth</td><td><code>session_id</code></td></tr>
          <tr><td><code>transcript</code></td><td>User speech</td><td><code>text, is_final</code></td></tr>
          <tr><td><code>agent_text</code></td><td>Agent response</td><td><code>text, is_complete</code></td></tr>
          <tr><td><code>agent_audio</code></td><td>Agent voice</td><td><code>data (base64 PCM 24kHz), sample_rate</code></td></tr>
          <tr><td><code>turn_complete</code></td><td>Turn done</td><td><code>turn.latency, turn.cost</code></td></tr>
          <tr><td><code>error</code></td><td>Error</td><td><code>error, stage</code></td></tr>
        </tbody>
      </table>

      <h3>Commands</h3>
      <table className="docs-table">
        <thead><tr><th>Message</th><th>Effect</th></tr></thead>
        <tbody>
          <tr><td><code>{"{ \"type\": \"say\", \"text\": \"Hello!\" }"}</code></td><td>Agent speaks this line directly</td></tr>
          <tr><td><code>{"{ \"type\": \"config\", \"system_prompt\": \"...\" }"}</code></td><td>Update prompt mid-session</td></tr>
          <tr><td><code>{"{ \"type\": \"ping\" }"}</code></td><td>Keep-alive (returns pong)</td></tr>
        </tbody>
      </table>

      <h3>Audio format</h3>
      <table className="docs-table">
        <thead><tr><th>Direction</th><th>Format</th><th>Sample Rate</th></tr></thead>
        <tbody>
          <tr><td>Input (mic)</td><td>PCM signed 16-bit little-endian, mono</td><td>16,000 Hz</td></tr>
          <tr><td>Output (agent)</td><td>PCM signed 16-bit little-endian, mono</td><td>24,000 Hz</td></tr>
        </tbody>
      </table>
    </DocsLayout>
  );
}
