"use client";
import DocsLayout from "@/components/DocsLayout";

export default function QuickstartDocs() {
  return (
    <DocsLayout>
      <h1>Quickstart</h1>
      <p>Get a voice AI agent running in under 2 minutes.</p>

      <h2>1. Create an account</h2>
      <p>Sign up at <a href="/signup">voicepipe.io/signup</a>. Free plan includes 100 minutes/month. No credit card required.</p>

      <h2>2. Get your API key</h2>
      <p>Go to <a href="/api-keys">API Keys</a> in the console and generate a key. It looks like <code>vp_xxxxxxxxxxxx</code>.</p>
      <p>This is the <strong>only credential you need</strong>.</p>

      <h2>3. Install the SDK</h2>
      <h3>Python</h3>
      <pre><code className="code-block">pip install voicepipe-client</code></pre>
      <h3>JavaScript / TypeScript</h3>
      <pre><code className="code-block">npm install @nishanth.kannan1/voicepipe</code></pre>

      <h2>4. Build your agent</h2>
      <h3>Python</h3>
      <pre><code className="code-block">{`from voicepipe_client import VoicePipeClient

agent = VoicePipeClient(
    api_key="vp_your_key_here",
    system_prompt="You are Maya, a support agent for Acme Corp. Be concise.",
    language="en",    # or "hi", "ta", "te", "kn", "ml", "bn", "gu", "mr"
)

@agent.on("turn")
def on_turn(turn):
    print(f"Latency: {turn['latency']['total_ms']}ms")
    print(f"Cost: \${turn['cost']['total_usd']:.4f}")

agent.start()  # captures mic, streams to VoicePipe, plays agent audio`}</code></pre>

      <h3>JavaScript</h3>
      <pre><code className="code-block">{`import VoicePipe from '@nishanth.kannan1/voicepipe';

const agent = VoicePipe({
  apiKey: 'vp_your_key_here',
  systemPrompt: 'You are Maya, a support agent for Acme Corp.',
  language: 'en',
});

agent.on('turn', (turn) => {
  console.log(\`Latency: \${turn.latency.total_ms}ms\`);
});

agent.start();  // requests mic permission, handles everything`}</code></pre>

      <h2>5. Monitor in the dashboard</h2>
      <p>Go to the <a href="/">console</a> to see real-time session data, latency, cost, and transcripts.</p>

      <h2>Next steps</h2>
      <ul>
        <li><a href="/docs/sdks">SDK Reference</a> — events, configuration, advanced usage</li>
        <li><a href="/docs/webhooks">Webhooks</a> — receive events at your server</li>
        <li><a href="/docs/languages">Languages</a> — 9 Indian language support</li>
      </ul>
    </DocsLayout>
  );
}
