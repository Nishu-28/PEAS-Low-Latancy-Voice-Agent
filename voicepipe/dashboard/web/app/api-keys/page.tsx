"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Shell from "@/components/Shell";
import { keys, APIKeyItem, isLoggedIn } from "@/lib/api";

export default function APIKeysPage() {
  const router = useRouter();
  const [keyList, setKeyList] = useState<APIKeyItem[]>([]);
  const [newKey, setNewKey] = useState("");
  const [label, setLabel] = useState("");
  const [generating, setGenerating] = useState(false);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!isLoggedIn()) { router.push("/login"); return; }
    loadKeys();
  }, []);

  async function loadKeys() {
    try {
      const k = await keys.list();
      setKeyList(k);
    } catch (e: any) {
      setErr(e.message);
    }
  }

  async function generateKey() {
    setGenerating(true);
    setErr("");
    setMsg("");
    setNewKey("");
    setCopied(false);
    try {
      const res = await keys.generate(label || "default");
      setNewKey(res.api_key);
      setLabel("");
      await loadKeys();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setGenerating(false);
    }
  }

  async function revokeKey(id: string) {
    if (!confirm("Revoke this key? Any integrations using it will stop working immediately.")) return;
    try {
      await keys.revoke(id);
      setMsg("Key revoked");
      await loadKeys();
    } catch (e: any) {
      setErr(e.message);
    }
  }

  function copyKey() {
    // navigator.clipboard requires HTTPS, so use fallback for localhost
    try {
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(newKey);
      } else {
        const textarea = document.createElement("textarea");
        textarea.value = newKey;
        textarea.style.position = "fixed";
        textarea.style.left = "-9999px";
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand("copy");
        document.body.removeChild(textarea);
      }
      setCopied(true);
      setTimeout(() => setCopied(false), 3000);
    } catch {
      // If all else fails, select the text so user can Ctrl+C
      const el = document.getElementById("api-key-display");
      if (el) {
        const range = document.createRange();
        range.selectNodeContents(el);
        const sel = window.getSelection();
        sel?.removeAllRanges();
        sel?.addRange(range);
      }
    }
  }

  const hasActiveKeys = keyList.some(k => k.active);

  return (
    <Shell>
      <h1 className="page-title">API Keys</h1>

      {err && <div style={{ color: "var(--red)", fontSize: 13, marginBottom: 12 }}>{err}</div>}
      {msg && <div style={{ color: "var(--green)", fontSize: 13, marginBottom: 12 }}>{msg}</div>}

      {/* Newly generated key — shown prominently until dismissed */}
      {newKey && (
        <div className="card" style={{ marginBottom: 24, borderColor: "var(--green)", borderWidth: 2 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
            <span style={{ color: "var(--green)", fontSize: 18 }}>&#10003;</span>
            <span style={{ fontWeight: 700, fontSize: 16 }}>API Key Generated</span>
          </div>

          <div style={{
            background: "var(--bg)", border: "1px solid var(--border)", borderRadius: 8,
            padding: 16, marginBottom: 12,
          }}>
            <div style={{ fontSize: 12, color: "var(--yellow)", fontWeight: 600, marginBottom: 10 }}>
              Copy this key now. You will NOT be able to see it again after leaving this page.
            </div>
            <div
              id="api-key-display"
              onClick={copyKey}
              style={{
                background: "#0d1117", borderRadius: 6, padding: "14px 16px",
                fontFamily: "monospace", fontSize: 14, wordBreak: "break-all",
                color: "var(--green)", letterSpacing: 0.5, lineHeight: 1.6,
                userSelect: "all", cursor: "pointer",
              }}
              title="Click to copy"
            >
              {newKey}
            </div>
          </div>

          <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
            <button className="btn btn-primary" onClick={copyKey} style={{ gap: 6 }}>
              {copied ? "Copied!" : "Copy API Key"}
            </button>
            <button className="btn btn-ghost" onClick={() => setNewKey("")}>
              I&apos;ve saved it
            </button>
          </div>

          <div style={{ marginTop: 16, fontSize: 13, color: "var(--text-dim)", lineHeight: 1.7 }}>
            <strong>Use it like this:</strong>
            <pre style={{
              background: "var(--bg)", borderRadius: 6, padding: 12, marginTop: 8,
              fontSize: 12, fontFamily: "monospace", overflowX: "auto",
            }}>
{`curl -X POST https://api.voicepipe.io/v1/sessions \\
  -H "X-API-Key: ${newKey}" \\
  -H "Content-Type: application/json" \\
  -d '{"system_prompt": "You are a helpful agent.", "language": "en"}'`}
            </pre>
          </div>
        </div>
      )}

      {/* No active keys warning */}
      {!hasActiveKeys && !newKey && keyList.length > 0 && (
        <div className="card" style={{ marginBottom: 20, borderColor: "var(--yellow)", borderWidth: 1 }}>
          <div style={{ color: "var(--yellow)", fontWeight: 600, marginBottom: 4 }}>
            No active API keys
          </div>
          <div style={{ color: "var(--text-dim)", fontSize: 13 }}>
            All your keys have been revoked. Generate a new one below to use VoicePipe.
          </div>
        </div>
      )}

      {/* Generate new key */}
      <div className="card" style={{ marginBottom: 24 }}>
        <div className="card-title">Generate New Key</div>
        <p style={{ color: "var(--text-dim)", fontSize: 13, margin: "4px 0 16px" }}>
          API keys authenticate your requests to VoicePipe. This is the only credential you need
          -- no Deepgram, Groq, or Cartesia keys required.
        </p>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <input
            className="input"
            placeholder="Key label (e.g., production, staging, mobile-app)"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && generateKey()}
            style={{ maxWidth: 350 }}
          />
          <button className="btn btn-primary" onClick={generateKey} disabled={generating}>
            {generating ? "Generating..." : "Generate Key"}
          </button>
        </div>
        <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 8 }}>
          Max 5 keys per account. Each key has full access to your plan.
        </div>
      </div>

      {/* Key list */}
      <div className="card" style={{ padding: 0 }}>
        <div style={{ padding: "16px 20px", borderBottom: "1px solid var(--border)" }}>
          <div className="card-title" style={{ margin: 0 }}>Your Keys</div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Label</th>
                <th>Key Preview</th>
                <th>Status</th>
                <th>Last Used</th>
                <th>Created</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {keyList.map((k) => (
                <tr key={k.id}>
                  <td style={{ fontWeight: 600 }}>{k.label}</td>
                  <td>
                    <code style={{ fontSize: 12, color: "var(--text-dim)", background: "var(--bg)", padding: "2px 8px", borderRadius: 4 }}>
                      vp_...{k.key_prefix.slice(0, 4)}
                    </code>
                  </td>
                  <td>
                    <span className={`badge ${k.active ? "badge-green" : "badge-red"}`}>
                      {k.active ? "active" : "revoked"}
                    </span>
                  </td>
                  <td style={{ fontSize: 13, color: "var(--text-dim)" }}>
                    {k.last_used_at ? new Date(k.last_used_at).toLocaleDateString() : "never"}
                  </td>
                  <td style={{ fontSize: 13, color: "var(--text-dim)" }}>
                    {new Date(k.created_at).toLocaleDateString()}
                  </td>
                  <td>
                    {k.active && (
                      <button
                        className="btn btn-ghost"
                        onClick={() => revokeKey(k.id)}
                        style={{ padding: "4px 10px", fontSize: 12, color: "var(--red)" }}
                      >
                        Revoke
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {keyList.length === 0 && (
                <tr>
                  <td colSpan={6} style={{ textAlign: "center", color: "var(--text-muted)", padding: 40 }}>
                    No API keys yet. Generate one above to get started.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* How to use section */}
      <div className="card" style={{ marginTop: 24 }}>
        <div className="card-title">How to use your API key</div>
        <div style={{ fontSize: 13, color: "var(--text-dim)", marginTop: 8, lineHeight: 1.8 }}>
          <p>Include your key in the <code>X-API-Key</code> header with every request:</p>
          <pre style={{
            background: "var(--bg)", borderRadius: 6, padding: 14, marginTop: 12,
            fontSize: 12, fontFamily: "monospace", overflowX: "auto", lineHeight: 1.7,
          }}>
{`# Create a voice session
curl -X POST https://api.voicepipe.io/v1/sessions \\
  -H "X-API-Key: vp_your_key_here" \\
  -H "Content-Type: application/json" \\
  -d '{"system_prompt": "You are a support agent.", "language": "hi"}'

# Response:
# {"session_id": "...", "websocket_url": "wss://...", ...}
# Connect to the websocket_url to start streaming audio.`}
          </pre>
          <p style={{ marginTop: 12 }}>
            That&apos;s it. No other API keys needed. VoicePipe handles STT, LLM, and TTS on our side.
          </p>
        </div>
      </div>
    </Shell>
  );
}
