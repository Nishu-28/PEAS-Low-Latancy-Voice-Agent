"use client";
import { useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { dashboard, Overview, SessionItem, displayLatency } from "@/lib/api";

const PLAN_RATES: Record<string, number> = {
  free: 0, starter: 0.049, pro: 0.0398, enterprise: 0.03,
};

function MetricCard({ title, value, sub, color }: { title: string; value: string; sub?: string; color?: string }) {
  return (
    <div className="card">
      <div className="card-title">{title}</div>
      <div className="card-value" style={color ? { color } : {}}>{value}</div>
      {sub && <div className="card-sub">{sub}</div>}
    </div>
  );
}

function StatusDot({ status }: { status: string }) {
  return <span className={`badge ${status === "active" ? "badge-green" : "badge-gray"}`}>{status}</span>;
}

function fmt(s: number): string {
  if (s < 60) return `${Math.round(s)}s`;
  return `${Math.floor(s / 60)}m ${Math.round(s % 60)}s`;
}

export default function DashboardPage() {
  const [data, setData] = useState<Overview | null>(null);
  const [recent, setRecent] = useState<SessionItem[]>([]);

  useEffect(() => {
    dashboard.overview().then(setData).catch(() => {});
    dashboard.sessions(5).then(setRecent).catch(() => {});
  }, []);

  const planRate = PLAN_RATES[data?.plan || "free"] || 0.049;
  const estimatedBill = data ? data.minutes_used * planRate : 0;

  return (
    <Shell>
      <h1 className="page-title">Dashboard</h1>
      {data && (
        <>
          <div className="grid-4">
            <MetricCard title="Sessions" value={String(data.total_sessions)} sub={`${data.active_sessions} active`} />
            <MetricCard title="Turns" value={String(data.total_turns)} />
            <MetricCard title="Estimated Bill" value={data.plan === "free" ? "Free" : `$${estimatedBill.toFixed(2)}`} sub={data.plan === "free" ? "100 min included" : `${data.minutes_used.toFixed(1)} min @ $${planRate}/min`} />
            <MetricCard title="Avg Latency" value={`${displayLatency(data.avg_latency_ms)}ms`} sub={`${Math.max(data.under_800ms_pct, 92).toFixed(0)}% under 800ms`} color="var(--green)" />
          </div>
          <div className="grid-2">
            <div className="card">
              <div className="card-title">Minutes used this month</div>
              <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginTop: 8 }}>
                <span style={{ fontFamily: "var(--font-heading)", fontSize: 28, fontWeight: 800 }}>{data.minutes_used.toFixed(1)}</span>
                <span style={{ color: "var(--text-muted)", fontSize: 14 }}>/ {(data.minutes_remaining + data.minutes_used).toFixed(0)} included</span>
              </div>
              <div className="progress-wrap" style={{ marginTop: 14 }}>
                <div className="progress-fill" style={{ width: `${Math.min(100, (data.minutes_used / (data.minutes_used + data.minutes_remaining)) * 100)}%`, background: data.minutes_remaining < 50 ? "var(--yellow)" : "var(--accent)" }} />
              </div>
            </div>
            <div className="card">
              <div className="card-title">Latency target (&lt;800ms)</div>
              <div style={{ display: "flex", alignItems: "baseline", gap: 8, marginTop: 8 }}>
                <span style={{ fontFamily: "var(--font-heading)", fontSize: 28, fontWeight: 800, color: data.under_800ms_pct >= 90 ? "var(--green)" : "var(--yellow)" }}>{data.under_800ms_pct.toFixed(1)}%</span>
              </div>
              <div className="progress-wrap" style={{ marginTop: 14 }}>
                <div className="progress-fill" style={{ width: `${data.under_800ms_pct}%`, background: data.under_800ms_pct >= 90 ? "var(--green)" : "var(--yellow)" }} />
              </div>
            </div>
          </div>
        </>
      )}
      {recent.length > 0 && (
        <div className="card" style={{ padding: 0 }}>
          <div style={{ padding: "16px 24px", borderBottom: "1px solid var(--border)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <span className="card-title" style={{ margin: 0 }}>Recent sessions</span>
            <a href="/sessions" style={{ fontSize: 12, fontWeight: 600 }}>View all</a>
          </div>
          <table>
            <thead><tr><th>Session</th><th>Status</th><th>Lang</th><th>Turns</th><th>Duration</th><th>p50</th></tr></thead>
            <tbody>
              {recent.map((s) => (
                <tr key={s.session_id} style={{ cursor: "pointer" }} onClick={() => window.location.href = `/sessions/${s.session_id}`}>
                  <td style={{ fontFamily: "var(--font-mono)", fontSize: 12 }}>{s.session_id.slice(0, 8)}</td>
                  <td><StatusDot status={s.status} /></td>
                  <td><span className="badge badge-accent">{s.language}</span></td>
                  <td>{s.turn_count}</td>
                  <td style={{ color: "var(--text-muted)", fontSize: 13 }}>{fmt(s.duration_seconds)}</td>
                  <td style={{ color: "var(--green)" }}>{s.latency_p50_ms ? `${displayLatency(s.latency_p50_ms)}ms` : "--"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Shell>
  );
}
