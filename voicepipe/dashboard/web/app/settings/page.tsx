"use client";
import { useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { dashboard, Settings } from "@/lib/api";

export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [webhookUrl, setWebhookUrl] = useState("");
  const [webhookSecret, setWebhookSecret] = useState("");
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    dashboard.settings().then((s) => { setSettings(s); setWebhookUrl(s.webhook_url || ""); }).catch((e) => setErr(e.message));
  }, []);

  async function saveWebhook() {
    setMsg(""); setErr("");
    try {
      const data: Record<string, string> = {};
      if (webhookUrl !== (settings?.webhook_url || "")) data.webhook_url = webhookUrl;
      if (webhookSecret) data.webhook_secret = webhookSecret;
      if (Object.keys(data).length === 0) return;
      await dashboard.updateSettings(data);
      setMsg("Webhook settings saved");
      setWebhookSecret("");
    } catch (e: any) {
      setErr(e.message);
    }
  }

  const PLAN_LABELS: Record<string, string> = {
    free: "Free (100 min/mo)", starter: "Starter (1,000 min/mo)",
    pro: "Pro (5,000 min/mo)", enterprise: "Enterprise (unlimited)",
  };

  return (
    <Shell>
      <h1 className="page-title">Settings</h1>
      {err && <div style={{ color: "var(--red)", fontSize: 13, marginBottom: 12 }}>{err}</div>}
      {msg && <div style={{ color: "var(--green)", fontSize: 13, marginBottom: 12 }}>{msg}</div>}
      {settings && (
        <>
          <div className="card" style={{ marginBottom: 20 }}>
            <div className="card-title">Account</div>
            <div style={{ display: "grid", gridTemplateColumns: "140px 1fr", gap: "10px 16px", marginTop: 12, fontSize: 14 }}>
              <span style={{ color: "var(--text-dim)" }}>Organization</span><span style={{ fontWeight: 600 }}>{settings.name}</span>
              <span style={{ color: "var(--text-dim)" }}>Email</span><span>{settings.email}</span>
              <span style={{ color: "var(--text-dim)" }}>Plan</span>
              <span><span className="badge badge-accent">{settings.plan}</span><span style={{ marginLeft: 8, color: "var(--text-muted)", fontSize: 12 }}>{PLAN_LABELS[settings.plan]}</span> &mdash; <a href="/plans" style={{ fontSize: 12 }}>Change plan</a></span>
              <span style={{ color: "var(--text-dim)" }}>Concurrent limit</span><span>{settings.max_concurrent_sessions} sessions</span>
              <span style={{ color: "var(--text-dim)" }}>Monthly limit</span><span>{settings.max_minutes_per_month} minutes</span>
              <span style={{ color: "var(--text-dim)" }}>Tenant ID</span><span style={{ fontFamily: "monospace", fontSize: 12 }}>{settings.tenant_id}</span>
            </div>
          </div>

          <div className="card" style={{ marginBottom: 20 }}>
            <div className="card-title">Webhook</div>
            <p style={{ color: "var(--text-dim)", fontSize: 13, marginTop: 4, marginBottom: 16 }}>
              Receive <code>turn.complete</code> and <code>session.ended</code> events at your endpoint.
            </p>
            <div style={{ marginBottom: 12 }}>
              <label style={{ fontSize: 13, color: "var(--text-dim)", display: "block", marginBottom: 4 }}>Webhook URL</label>
              <input className="input" placeholder="https://your-server.com/webhooks/voicepipe" value={webhookUrl} onChange={(e) => setWebhookUrl(e.target.value)} />
            </div>
            <div style={{ marginBottom: 16 }}>
              <label style={{ fontSize: 13, color: "var(--text-dim)", display: "block", marginBottom: 4 }}>Signing Secret (for HMAC-SHA256 verification)</label>
              <input className="input" type="password" placeholder="whsec_xxxxxxxxxxxxxxxx" value={webhookSecret} onChange={(e) => setWebhookSecret(e.target.value)} />
            </div>
            <button className="btn btn-primary" onClick={saveWebhook}>Save Webhook</button>
          </div>

          <div className="card">
            <div className="card-title">API Keys</div>
            <p style={{ color: "var(--text-dim)", fontSize: 13, marginTop: 4 }}>
              Manage your API keys from the <a href="/api-keys">API Keys page</a>.
            </p>
          </div>
        </>
      )}
    </Shell>
  );
}
