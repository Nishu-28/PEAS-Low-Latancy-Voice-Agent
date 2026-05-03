"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Shell from "@/components/Shell";
import { dashboard, SessionItem, displayLatency } from "@/lib/api";

const LANGS: Record<string, string> = {
  en: "English", hi: "Hindi", ta: "Tamil", te: "Telugu", kn: "Kannada",
  ml: "Malayalam", bn: "Bengali", gu: "Gujarati", mr: "Marathi",
};

function StatusDot({ status }: { status: string }) {
  return <span className={`badge ${status === "active" ? "badge-green" : "badge-gray"}`}>{status}</span>;
}

function formatDuration(s: number): string {
  if (s < 60) return `${Math.round(s)}s`;
  return `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`;
}

export default function SessionsPage() {
  const router = useRouter();
  const [sessions, setSessions] = useState<SessionItem[]>([]);
  const [filter, setFilter] = useState("");
  const [page, setPage] = useState(0);
  const [err, setErr] = useState("");
  const [ending, setEnding] = useState("");

  function load() {
    dashboard.sessions(50, page * 50, filter || undefined).then(setSessions).catch((e) => setErr(e.message));
  }

  useEffect(() => { load(); }, [filter, page]);

  async function endSession(e: React.MouseEvent, id: string) {
    e.stopPropagation();
    if (!confirm("End this session? The voice connection will be closed.")) return;
    setEnding(id);
    try {
      await dashboard.endSession(id);
      load();
    } catch (err: any) {
      setErr(err.message);
    } finally {
      setEnding("");
    }
  }

  return (
    <Shell>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24 }}>
        <h1 className="page-title" style={{ marginBottom: 0 }}>Sessions</h1>
        <div style={{ display: "flex", gap: 8 }}>
          {["", "active", "ended"].map((f) => (
            <button
              key={f}
              className={`btn ${filter === f ? "btn-primary" : "btn-ghost"}`}
              onClick={() => { setFilter(f); setPage(0); }}
              style={{ padding: "6px 14px", fontSize: 13 }}
            >
              {f || "All"}
            </button>
          ))}
        </div>
      </div>

      {err && <div style={{ color: "var(--red)", marginBottom: 16, fontSize: 13 }}>{err}</div>}

      <div className="card" style={{ padding: 0 }}>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Session ID</th>
                <th>Status</th>
                <th>Language</th>
                <th>Turns</th>
                <th>p50 Latency</th>
                <th>Duration</th>
                <th>Started</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {sessions.map((s) => (
                <tr
                  key={s.session_id}
                  onClick={() => router.push(`/sessions/${s.session_id}`)}
                  style={{ cursor: "pointer" }}
                >
                  <td style={{ fontFamily: "var(--font-mono)", fontSize: 12 }}>{s.session_id.slice(0, 8)}...</td>
                  <td><StatusDot status={s.status} /></td>
                  <td><span className="badge badge-accent">{LANGS[s.language] || s.language}</span></td>
                  <td>{s.turn_count}</td>
                  <td style={{ color: "var(--green)" }}>
                    {s.latency_p50_ms ? `${displayLatency(s.latency_p50_ms)}ms` : "--"}
                  </td>
                  <td>{formatDuration(s.duration_seconds)}</td>
                  <td style={{ color: "var(--text-muted)", fontSize: 13 }}>{new Date(s.started_at).toLocaleDateString()}</td>
                  <td>
                    {s.status === "active" && (
                      <button
                        className="btn btn-sm btn-ghost"
                        style={{ color: "var(--red)", fontSize: 11, padding: "4px 10px" }}
                        onClick={(e) => endSession(e, s.session_id)}
                        disabled={ending === s.session_id}
                      >
                        {ending === s.session_id ? "Ending..." : "End"}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
              {sessions.length === 0 && (
                <tr><td colSpan={8} style={{ textAlign: "center", color: "var(--text-muted)", padding: 40 }}>No sessions found</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {sessions.length >= 50 && (
        <div style={{ display: "flex", justifyContent: "center", gap: 8, marginTop: 16 }}>
          <button className="btn btn-ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
          <button className="btn btn-ghost" onClick={() => setPage(page + 1)}>Next</button>
        </div>
      )}
    </Shell>
  );
}
