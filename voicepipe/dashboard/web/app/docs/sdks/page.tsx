"use client";
import DocsLayout from "@/components/DocsLayout";

export default function SDKsDocs() {
  return (
    <DocsLayout>
      <h1>SDKs</h1>
      <p>Client libraries for Python and JavaScript. Install, pass your API key, and call <code>start()</code>.</p>

      <h2>Python SDK</h2>
      <h3>Installation</h3>
      <pre><code className="code-block">pip install voicepipe-client</code></pre>

      <h3>Basic usage</h3>
      <pre><code className="code-block">{`from voicepipe_client import VoicePipeClient

agent = VoicePipeClient(
    api_key="vp_your_key_here",
    system_prompt="You are a helpful support agent.",
    language="hi",
)

agent.start()   # blocks until Ctrl+C`}</code></pre>

      <h3>Event handling</h3>
      <pre><code className="code-block">{`@agent.on("turn")
def on_turn(turn):
    print(f"User: {turn['user_text']}")
    print(f"Agent: {turn['agent_text']}")
    print(f"Latency: {turn['latency']['total_ms']}ms")
    print(f"Cost: \${turn['cost']['total_usd']:.4f}")

@agent.on("transcript")
def on_transcript(data):
    if data["is_final"]:
        print(f"User said: {data['text']}")

@agent.on("error")
def on_error(data):
    print(f"Error: {data['error']}")`}</code></pre>

      <h3>Async usage</h3>
      <pre><code className="code-block">{`import asyncio

async def main():
    agent = VoicePipeClient(api_key="vp_xxx", system_prompt="...")
    await agent.start_async()

asyncio.run(main())`}</code></pre>

      <h3>Configuration options</h3>
      <table className="docs-table">
        <thead><tr><th>Parameter</th><th>Default</th><th>Description</th></tr></thead>
        <tbody>
          <tr><td><code>api_key</code></td><td>required</td><td>Your VoicePipe API key</td></tr>
          <tr><td><code>system_prompt</code></td><td>"You are a helpful voice assistant."</td><td>What the agent should do</td></tr>
          <tr><td><code>language</code></td><td>"en"</td><td>Language code (en, hi, ta, te, kn, ml, bn, gu, mr)</td></tr>
          <tr><td><code>api_url</code></td><td>https://api.voicepipe.io</td><td>API server URL</td></tr>
          <tr><td><code>temperature</code></td><td>0.6</td><td>AI creativity (0.0 - 2.0)</td></tr>
          <tr><td><code>max_tokens</code></td><td>80</td><td>Max response length</td></tr>
          <tr><td><code>allow_interruptions</code></td><td>true</td><td>Let users interrupt the agent</td></tr>
        </tbody>
      </table>

      <h3>Events</h3>
      <table className="docs-table">
        <thead><tr><th>Event</th><th>Data</th><th>When</th></tr></thead>
        <tbody>
          <tr><td><code>ready</code></td><td><code>{"{ session_id }"}</code></td><td>Agent is connected and listening</td></tr>
          <tr><td><code>transcript</code></td><td><code>{"{ text, is_final }"}</code></td><td>User speech transcribed</td></tr>
          <tr><td><code>agent_text</code></td><td><code>{"{ text, is_complete }"}</code></td><td>Agent response text</td></tr>
          <tr><td><code>turn</code></td><td><code>{"{ latency, cost, user_text, agent_text }"}</code></td><td>Full turn complete</td></tr>
          <tr><td><code>error</code></td><td><code>{"{ error }"}</code></td><td>Something went wrong</td></tr>
        </tbody>
      </table>

      <h2 id="javascript">JavaScript SDK</h2>
      <h3>Installation</h3>
      <pre><code className="code-block">npm install @nishanth.kannan1/voicepipe</code></pre>

      <h3>Basic usage</h3>
      <pre><code className="code-block">{`import VoicePipe from '@nishanth.kannan1/voicepipe';

const agent = VoicePipe({
  apiKey: 'vp_your_key_here',
  systemPrompt: 'You are a helpful support agent.',
  language: 'hi',
});

agent.on('turn', (turn) => {
  console.log(\`Latency: \${turn.latency.total_ms}ms\`);
});

agent.start();  // requests mic, handles everything`}</code></pre>

      <h3>React integration</h3>
      <pre><code className="code-block">{`import { useEffect, useRef } from 'react';
import VoicePipe from '@nishanth.kannan1/voicepipe';

function VoiceAgent() {
  const agentRef = useRef(null);

  useEffect(() => {
    const agent = VoicePipe({
      apiKey: process.env.NEXT_PUBLIC_VOICEPIPE_KEY,
      systemPrompt: 'You are a support agent.',
    });
    agent.on('turn', (turn) => { /* update UI */ });
    agentRef.current = agent;
    return () => agent.stop();
  }, []);

  return <button onClick={() => agentRef.current?.start()}>Start</button>;
}`}</code></pre>

      <h3>Stop and cleanup</h3>
      <pre><code className="code-block">{`agent.stop();

console.log(agent.getSessionId());
console.log(agent.getTurnCount());`}</code></pre>
    </DocsLayout>
  );
}
