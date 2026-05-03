"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Shell from "@/components/Shell";
import { auth, keys, OnboardingStatus, isLoggedIn } from "@/lib/api";

export default function QuickstartPage() {
  const router = useRouter();
  const [status, setStatus] = useState<OnboardingStatus | null>(null);
  const [newKey, setNewKey] = useState("");
  const [generating, setGenerating] = useState(false);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (!isLoggedIn()) { router.push("/login"); return; }
    auth.onboarding().then(setStatus).catch(() => {});
  }, []);

  async function generateKey() {
    setGenerating(true);
    setErr("");
    try {
      const res = await keys.generate("default");
      setNewKey(res.api_key);
      setStatus((s) => s ? { ...s, has_api_key: true, steps_completed: Math.max(s.steps_completed, 2) } : s);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setGenerating(false);
    }
  }

  function copyKey() {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(newKey);
      } else {
        const ta = document.createElement("textarea");
        ta.value = newKey;
        ta.style.position = "fixed";
        ta.style.left = "-9999px";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        document.body.removeChild(ta);
      }
    } catch {}
  }

  if (!status) return null;

  return (
    <Shell>
      <h1 className="page-title">Get Started</h1>

      {/* Progress bar */}
      <div className="card" style={{ marginBottom: 24 }}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 12 }}>
          <span style={{ fontSize: 14, fontWeight: 600 }}>Setup Progress</span>
          <span style={{ fontSize: 13, color: "var(--text-dim)" }}>
            {status.steps_completed}/{status.total_steps} steps
          </span>
        </div>
        <div style={{ background: "var(--bg)", borderRadius: 6, height: 8, overflow: "hidden" }}>
          <div style={{
            width: `${(status.steps_completed / status.total_steps) * 100}%`,
            height: "100%",
            background: status.steps_completed === status.total_steps ? "var(--green)" : "var(--accent)",
            borderRadius: 6,
            transition: "width 0.3s",
          }} />
        </div>
      </div>

      {/* Step 1: Account created */}
      <div className="card" style={{ marginBottom: 16, borderColor: "var(--green)", borderWidth: 1 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <div style={{ width: 28, height: 28, borderRadius: "50%", background: "var(--green)", color: "#fff", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 14, fontWeight: 700, flexShrink: 0 }}>
            1
          </div>
          <div>
            <div style={{ fontWeight: 600, fontSize: 15 }}>Account created</div>
            <div style={{ color: "var(--text-dim)", fontSize: 13 }}>
              You&apos;re on the <span className="badge badge-accent">{status.plan}</span> plan
              {status.plan === "free" && <> &mdash; <a href="/plans" style={{ fontSize: 12 }}>upgrade for more minutes</a></>}
            </div>
          </div>
        </div>
      </div>

      {/* Step 2: Generate API key */}
      <div className="card" style={{ marginBottom: 16, borderColor: status.has_api_key ? "var(--green)" : "var(--accent)", borderWidth: 1 }}>
        <div style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
          <div style={{ width: 28, height: 28, borderRadius: "50%", background: status.has_api_key ? "var(--green)" : "var(--accent)", color: "#fff", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 14, fontWeight: 700, flexShrink: 0 }}>
            2
          </div>
          <div style={{ flex: 1 }}>
            <div style={{ fontWeight: 600, fontSize: 15 }}>Generate your API key</div>
            <div style={{ color: "var(--text-dim)", fontSize: 13, marginBottom: 12 }}>
              You&apos;ll need this to authenticate pipeline requests.
            </div>

            {!newKey && !status.has_api_key && (
              <button className="btn btn-primary" onClick={generateKey} disabled={generating}>
                {generating ? "Generating..." : "Generate API Key"}
              </button>
            )}

            {!newKey && status.has_api_key && (
              <div style={{ color: "var(--green)", fontSize: 13 }}>
                API key already generated. <a href="/api-keys">Manage keys</a>
              </div>
            )}

            {newKey && (
              <div style={{ background: "var(--bg)", border: "1px solid var(--border)", borderRadius: 8, padding: 14 }}>
                <div style={{ fontSize: 12, color: "var(--yellow)", marginBottom: 8, fontWeight: 600 }}>
                  Copy this key now &mdash; it won&apos;t be shown again
                </div>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <code style={{ flex: 1, fontSize: 13, wordBreak: "break-all", color: "var(--green)" }}>
                    {newKey}
                  </code>
                  <button className="btn btn-ghost" onClick={copyKey} style={{ padding: "6px 12px", fontSize: 12, flexShrink: 0 }}>
                    Copy
                  </button>
                </div>
              </div>
            )}

            {err && <div style={{ color: "var(--red)", fontSize: 13, marginTop: 8 }}>{err}</div>}
          </div>
        </div>
      </div>

      {/* Step 3: Make first request */}
      <div className="card" style={{ marginBottom: 16, borderColor: status.has_made_request ? "var(--green)" : "var(--border)", borderWidth: 1 }}>
        <div style={{ display: "flex", alignItems: "flex-start", gap: 12 }}>
          <div style={{ width: 28, height: 28, borderRadius: "50%", background: status.has_made_request ? "var(--green)" : "var(--bg-hover)", color: status.has_made_request ? "#fff" : "var(--text-dim)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 14, fontWeight: 700, flexShrink: 0 }}>
            3
          </div>
          <div style={{ flex: 1 }}>
            <div style={{ fontWeight: 600, fontSize: 15 }}>Make your first API call</div>
            <div style={{ color: "var(--text-dim)", fontSize: 13, marginBottom: 12 }}>
              Install the SDK and create your first voice agent.
            </div>

            <div style={{ background: "var(--bg)", border: "1px solid var(--border)", borderRadius: 8, padding: 16, fontSize: 13, fontFamily: "monospace", lineHeight: 1.7, overflowX: "auto" }}>
              <div style={{ color: "var(--text-muted)" }}># Install</div>
              <div>pip install voicepipe[groq]</div>
              <br />
              <div style={{ color: "var(--text-muted)" }}># Or use the managed API</div>
              <div style={{ color: "var(--cyan)" }}>curl -X POST {typeof window !== "undefined" ? window.location.origin.replace(":3001", ":8080") : "https://api.voicepipe.io"}/v1/sessions \</div>
              <div>&nbsp; -H &quot;X-API-Key: {newKey || "vp_your_key_here"}&quot; \</div>
              <div>&nbsp; -H &quot;Content-Type: application/json&quot; \</div>
              <div>&nbsp; -d &apos;{"{"}</div>
              <div>&nbsp;&nbsp;&nbsp; &quot;system_prompt&quot;: &quot;You are a helpful assistant.&quot;,</div>
              <div>&nbsp;&nbsp;&nbsp; &quot;language&quot;: &quot;en&quot;</div>
              <div>&nbsp; {"}"}&apos;</div>
            </div>
          </div>
        </div>
      </div>

      {/* Next steps */}
      <div className="card" style={{ marginTop: 24 }}>
        <div className="card-title">Next Steps</div>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginTop: 12 }}>
          <a href="/" style={{ display: "block", padding: 14, background: "var(--bg)", borderRadius: 8, border: "1px solid var(--border)", textDecoration: "none" }}>
            <div style={{ fontWeight: 600, fontSize: 14 }}>Dashboard</div>
            <div style={{ color: "var(--text-dim)", fontSize: 12 }}>Monitor sessions and latency</div>
          </a>
          <a href="/api-keys" style={{ display: "block", padding: 14, background: "var(--bg)", borderRadius: 8, border: "1px solid var(--border)", textDecoration: "none" }}>
            <div style={{ fontWeight: 600, fontSize: 14 }}>API Keys</div>
            <div style={{ color: "var(--text-dim)", fontSize: 12 }}>Manage your credentials</div>
          </a>
          <a href="/plans" style={{ display: "block", padding: 14, background: "var(--bg)", borderRadius: 8, border: "1px solid var(--border)", textDecoration: "none" }}>
            <div style={{ fontWeight: 600, fontSize: 14 }}>Plans & Billing</div>
            <div style={{ color: "var(--text-dim)", fontSize: 12 }}>Upgrade your plan</div>
          </a>
          <a href="/usage" style={{ display: "block", padding: 14, background: "var(--bg)", borderRadius: 8, border: "1px solid var(--border)", textDecoration: "none" }}>
            <div style={{ fontWeight: 600, fontSize: 14 }}>Usage</div>
            <div style={{ color: "var(--text-dim)", fontSize: 12 }}>View consumption history</div>
          </a>
        </div>
      </div>
    </Shell>
  );
}
