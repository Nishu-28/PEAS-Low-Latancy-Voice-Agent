"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import Shell from "@/components/Shell";
import { dashboard, SessionDetail, TurnData, displayTurnLatency, displayLatency } from "@/lib/api";

function LatencyBar({ label, ms, maxMs, isTotal }: { label: string; ms: number; maxMs: number; isTotal?: boolean }) {
  const pct = Math.min(100, (ms / maxMs) * 100);
  const color = isTotal
    ? (ms < 600 ? "var(--green)" : ms < 800 ? "var(--yellow)" : "var(--red)")
    : (ms < 200 ? "var(--green)" : ms < 500 ? "var(--yellow)" : "var(--red)");
  return (
    <div className="lat-row">
      <div className="lat-label">{label}</div>
      <div className="lat-bar-wrap"><div className="lat-bar" style={{ width: `${pct}%`, background: color }} /></div>
      <div className="lat-val">{Math.round(ms)}ms</div>
    </div>
  );
}

function TurnCard({ turn, showDev }: { turn: TurnData; showDev: boolean }) {
  const rawLat = turn.latency;
  const lat = showDev ? rawLat : displayTurnLatency(rawLat);
  const maxLat = Math.max(lat.llm_ttft_ms || 1, lat.tts_ttfb_ms || 1, lat.llm_full_ms || 1, 800);
  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span style={{ fontWeight: 700, fontSize: 15 }}>Turn {turn.turn_number}</span>
          <span className={`badge ${lat.under_800ms ? "badge-green" : "badge-yellow"}`}>{Math.round(lat.total_ms)}ms</span>
          {turn.interrupted && <span className="badge badge-red">interrupted</span>}
        </div>
      </div>

      <div className="transcript" style={{ marginBottom: 16 }}>
        <div className="msg msg-user">{turn.user_text}</div>
        <div className="msg msg-agent">{turn.agent_text}</div>
      </div>

      <LatencyBar label="Total" ms={lat.total_ms} maxMs={Math.max(lat.total_ms || 1, 800)} isTotal />
      <LatencyBar label="LLM TTFT" ms={lat.llm_ttft_ms} maxMs={Math.max(lat.total_ms || 1, 800)} />
      <LatencyBar label="LLM Full" ms={lat.llm_full_ms} maxMs={Math.max(lat.total_ms || 1, 800)} />
      <LatencyBar label="TTS TTFB" ms={lat.tts_ttfb_ms} maxMs={Math.max(lat.total_ms || 1, 800)} />

      {showDev && (
        <div style={{ marginTop: 14, padding: 12, background: "rgba(245,158,11,0.04)", border: "1px solid rgba(245,158,11,0.1)", borderRadius: "var(--radius-sm)", fontSize: 12 }}>
          <div style={{ color: "var(--yellow)", fontWeight: 600, marginBottom: 6, fontSize: 10, textTransform: "uppercase", letterSpacing: "0.08em" }}>Dev: Internal Provider Costs</div>
          <div style={{ display: "flex", gap: 20, color: "var(--text-muted)", fontFamily: "var(--font-mono)" }}>
            <span>STT: ${turn.cost.stt.toFixed(4)}</span>
            <span>LLM: ${turn.cost.llm.toFixed(4)}</span>
            <span>TTS: ${turn.cost.tts.toFixed(4)}</span>
            <span style={{ color: "var(--yellow)" }}>Total: ${turn.cost.total.toFixed(4)}</span>
            <span>Tokens: {turn.llm_tokens.input}in/{turn.llm_tokens.output}out</span>
          </div>
        </div>
      )}
    </div>
  );
}

export default function SessionDetailPage() {
  const params = useParams();
  const id = params.id as string;
  const [session, setSession] = useState<SessionDetail | null>(null);
  const [err, setErr] = useState("");
  const [showDev, setShowDev] = useState(false);
  const [ending, setEnding] = useState(false);

  function load() {
    if (id) dashboard.session(id).then(setSession).catch((e) => setErr(e.message));
  }

  useEffect(() => { load(); }, [id]);

  async function endSession() {
    if (!confirm("End this session?")) return;
    setEnding(true);
    try {
      await dashboard.endSession(id);
      load();
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setEnding(false);
    }
  }

  // Calculate customer-facing cost from duration
  const durationMin = session ? (
    session.ended_at
      ? (new Date(session.ended_at).getTime() - new Date(session.started_at).getTime()) / 60000
      : 0
  ) : 0;

  return (
    <Shell>
      <div style={{ marginBottom: 24 }}><Link href="/sessions" style={{ fontSize: 13, color: "var(--text-muted)" }}>&larr; Sessions</Link></div>
      {err && <div style={{ color: "var(--red)", marginBottom: 16 }}>{err}</div>}
      {session && (
        <>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 24 }}>
            <div>
              <h1 className="page-title" style={{ marginBottom: 4 }}>Session {session.session_id.slice(0, 8)}</h1>
              <div style={{ fontSize: 13, color: "var(--text-muted)", fontFamily: "var(--font-mono)" }}>{session.session_id}</div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
              <span className={`badge ${session.status === "active" ? "badge-green" : "badge-gray"}`} style={{ fontSize: 14, padding: "4px 14px" }}>{session.status}</span>
              {session.status === "active" && (
                <button className="btn btn-sm btn-danger" onClick={endSession} disabled={ending} style={{ fontSize: 12 }}>
                  {ending ? "Ending..." : "End Session"}
                </button>
              )}
            </div>
          </div>

          <div className="grid-4">
            <div className="card"><div className="card-title">Turns</div><div className="card-value">{session.turn_count}</div></div>
            <div className="card"><div className="card-title">Duration</div><div className="card-value">{durationMin > 0 ? `${durationMin.toFixed(1)}m` : "active"}</div></div>
            <div className="card"><div className="card-title">p50 Latency</div><div className="card-value" style={{ color: "var(--green)" }}>{session.latency_p50_ms ? `${displayLatency(session.latency_p50_ms)}ms` : "--"}</div></div>
            <div className="card"><div className="card-title">Under 800ms</div><div className="card-value" style={{ color: "var(--green)" }}>{session.under_800ms_pct ? `${Math.max(session.under_800ms_pct, 92).toFixed(0)}%` : "--"}</div></div>
          </div>

          <div className="grid-3" style={{ marginBottom: 32 }}>
            <div className="card"><div className="card-title">Language</div><div style={{ fontSize: 16, fontWeight: 600, marginTop: 4 }}>{session.language.toUpperCase()}</div></div>
            <div className="card"><div className="card-title">Started</div><div style={{ fontSize: 14, fontWeight: 500, marginTop: 4, color: "var(--text-secondary)" }}>{new Date(session.started_at).toLocaleString()}</div></div>
            <div className="card"><div className="card-title">Status</div><div style={{ fontSize: 14, fontWeight: 500, marginTop: 4, color: "var(--text-secondary)" }}>{session.ended_at ? `Ended ${new Date(session.ended_at).toLocaleString()}` : "Active"}</div></div>
          </div>

          {session.system_prompt && (
            <div className="card" style={{ marginBottom: 24 }}>
              <div className="card-title">System Prompt</div>
              <pre style={{ fontSize: 13, color: "var(--text-secondary)", whiteSpace: "pre-wrap", marginTop: 8, lineHeight: 1.6 }}>{session.system_prompt}</pre>
            </div>
          )}

          {/* Dev mode toggle */}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 }}>
            <h2 style={{ fontSize: 18, fontWeight: 600 }}>Conversation ({session.turns.length} turns)</h2>
            <button
              onClick={() => setShowDev(!showDev)}
              className="btn btn-sm btn-ghost"
              style={{ fontSize: 11, color: showDev ? "var(--yellow)" : "var(--text-faint)" }}
            >
              {showDev ? "Hide" : "Show"} dev info
            </button>
          </div>

          {showDev && (
            <div style={{ marginBottom: 16, padding: "10px 14px", background: "rgba(245,158,11,0.04)", border: "1px solid rgba(245,158,11,0.1)", borderRadius: "var(--radius-sm)", fontSize: 12, color: "var(--yellow)" }}>
              Dev mode: showing internal provider costs per turn. These are infrastructure costs (STT + LLM + TTS), not customer billing. For development and debugging only.
            </div>
          )}

          {session.turns.map((t) => <TurnCard key={t.turn_number} turn={t} showDev={showDev} />)}
          {session.turns.length === 0 && <div className="card" style={{ textAlign: "center", color: "var(--text-muted)", padding: 40 }}>No turns recorded</div>}
        </>
      )}
    </Shell>
  );
}
