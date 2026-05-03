"use client";
import DocsLayout from "@/components/DocsLayout";

export default function LanguagesDocs() {
  return (
    <DocsLayout>
      <h1>Supported Languages</h1>
      <p>VoicePipe supports 9 languages. Pass the language code when creating your agent.</p>

      <h2>Language Codes</h2>
      <table className="docs-table">
        <thead><tr><th>Code</th><th>Language</th><th>Typical Latency</th></tr></thead>
        <tbody>
          <tr><td><code>en</code></td><td>English</td><td>~400-600ms</td></tr>
          <tr><td><code>hi</code></td><td>Hindi</td><td>~450-650ms</td></tr>
          <tr><td><code>ta</code></td><td>Tamil</td><td>~500-750ms</td></tr>
          <tr><td><code>te</code></td><td>Telugu</td><td>~500-750ms</td></tr>
          <tr><td><code>kn</code></td><td>Kannada</td><td>~500-750ms</td></tr>
          <tr><td><code>ml</code></td><td>Malayalam</td><td>~500-750ms</td></tr>
          <tr><td><code>bn</code></td><td>Bengali</td><td>~500-750ms</td></tr>
          <tr><td><code>gu</code></td><td>Gujarati</td><td>~500-750ms</td></tr>
          <tr><td><code>mr</code></td><td>Marathi</td><td>~500-750ms</td></tr>
        </tbody>
      </table>

      <h2>Usage</h2>
      <pre><code className="code-block">{`# Python
agent = VoicePipeClient(api_key="vp_xxx", system_prompt="...", language="ta")

// JavaScript
const agent = VoicePipe({ apiKey: 'vp_xxx', systemPrompt: '...', language: 'ta' });`}</code></pre>

      <h2>Code-switching</h2>
      <p>
        VoicePipe handles code-switching naturally. If a user mixes Hindi and English mid-sentence
        (common in Indian tech conversations), the agent responds appropriately. Technical terms
        like "API", "database", "server" stay in English automatically.
      </p>
    </DocsLayout>
  );
}
