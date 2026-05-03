"use client";
import DocsLayout from "@/components/DocsLayout";
import Link from "next/link";

export default function DocsIndex() {
  return (
    <DocsLayout>
      <h1>VoicePipe Documentation</h1>
      <p>Build real-time voice AI agents with one API key. Sub-800ms latency, 9 Indian languages.</p>

      <h2>What is VoicePipe?</h2>
      <p>
        VoicePipe is a managed voice AI service. You provide a system prompt and an API key —
        we handle everything else. Your users speak, the AI agent responds in natural voice, all under 800ms.
      </p>
      <p>No AI infrastructure to manage. No provider keys to juggle. Just install the SDK and call <code>start()</code>.</p>

      <h2>Quick links</h2>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginBottom: 20 }}>
        {[
          { href: "/docs/quickstart", title: "Quickstart", desc: "Get your first voice agent running in 2 minutes" },
          { href: "/docs/sdks", title: "SDKs", desc: "Python and JavaScript client libraries" },
          { href: "/docs/webhooks", title: "Webhooks", desc: "Receive conversation events at your server" },
          { href: "/docs/languages", title: "Languages", desc: "9 supported Indian languages" },
        ].map((link) => (
          <Link key={link.href} href={link.href} style={{ display: "block", padding: 16, background: "var(--bg-card)", border: "1px solid var(--border)", borderRadius: "var(--radius)", textDecoration: "none", transition: "border-color 0.15s" }}>
            <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 4, color: "var(--text)" }}>{link.title}</div>
            <div style={{ fontSize: 12, color: "var(--text-muted)" }}>{link.desc}</div>
          </Link>
        ))}
      </div>

      <h2>How it works</h2>
      <p>Install our SDK, pass your API key and system prompt, call <code>start()</code>:</p>
      <pre><code className="code-block">{`# pip install voicepipe-client
from voicepipe_client import VoicePipeClient

agent = VoicePipeClient(
    api_key="vp_xxx",
    system_prompt="You are a support agent for Acme Corp.",
    language="hi",
)
agent.start()  # mic, AI, speaker — all handled`}</code></pre>

      <p>The SDK handles session creation, audio streaming, and playback internally. Your API key (<code>vp_xxx</code>) is the only credential you need.</p>

      <h2>Supported languages</h2>
      <p>English, Hindi, Tamil, Telugu, Kannada, Malayalam, Bengali, Gujarati, and Marathi. Pass the language code when creating your agent — VoicePipe automatically selects the best voice for that language.</p>
    </DocsLayout>
  );
}
