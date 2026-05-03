"use client";
import DocsLayout from "@/components/DocsLayout";

export default function WebhooksDocs() {
  return (
    <DocsLayout>
      <h1>Webhooks</h1>
      <p>Receive events when conversations happen. Configure your webhook URL in <a href="/settings">Settings</a>.</p>

      <h2>Setup</h2>
      <ol>
        <li>Go to <a href="/settings">Settings</a> in the console</li>
        <li>Enter your webhook URL (e.g., <code>https://your-server.com/webhooks/voicepipe</code>)</li>
        <li>Optionally set a signing secret for verification</li>
        <li>Save — VoicePipe will start sending events immediately</li>
      </ol>

      <h2>Events</h2>
      <table className="docs-table">
        <thead><tr><th>Event</th><th>When</th><th>Use Case</th></tr></thead>
        <tbody>
          <tr><td><code>turn.complete</code></td><td>After each conversation turn</td><td>Log to CRM, trigger actions</td></tr>
          <tr><td><code>session.ended</code></td><td>When a session closes</td><td>Generate reports, update records</td></tr>
        </tbody>
      </table>

      <h2>Payload example</h2>
      <pre><code className="code-block">{`{
  "event": "turn.complete",
  "event_id": "evt_abc123",
  "timestamp": 1713456000,
  "session_id": "762fdb2d-...",
  "data": {
    "turn": 3,
    "user_text": "I want to return my order",
    "agent_text": "Sure, what is your order number?",
    "latency": { "total_ms": 520 },
    "cost": { "total_usd": 0.0029 }
  }
}`}</code></pre>

      <h2>Verifying signatures</h2>
      <p>If you set a signing secret, every webhook includes an <code>X-VoicePipe-Signature</code> header. Verify it to ensure the request is from VoicePipe:</p>

      <pre><code className="code-block">{`# Python
import hmac, hashlib

def verify(body, headers, secret):
    msg = f"{headers['X-VoicePipe-Event-ID']}.{headers['X-VoicePipe-Timestamp']}.{body}"
    expected = hmac.new(secret.encode(), msg.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(f"sha256={expected}", headers["X-VoicePipe-Signature"])`}</code></pre>

      <h2>Retry policy</h2>
      <p>Failed deliveries are retried up to 4 times with increasing delays (10s, 30s, 90s, 5min). A delivery is successful if your endpoint returns a <code>2xx</code> status code.</p>
    </DocsLayout>
  );
}
