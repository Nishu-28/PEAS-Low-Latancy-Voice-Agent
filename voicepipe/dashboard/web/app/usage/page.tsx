"use client";
import { useEffect, useState } from "react";
import Shell from "@/components/Shell";
import { dashboard, UsagePeriod } from "@/lib/api";

function BarChart({ data, valueKey, color }: { data: UsagePeriod[]; valueKey: keyof UsagePeriod; color: string }) {
  const values = data.map((d) => d[valueKey] as number);
  const maxVal = Math.max(...values, 1);
  return (
    <div className="bar-chart">
      {data.map((d, i) => (
        <div key={d.period} className="bar-col">
          <div className="bar" style={{ height: `${(values[i] / maxVal) * 100}%`, background: color }} title={`${d.period}: ${values[i]}`} />
          <div className="bar-label">{d.period.slice(5)}</div>
        </div>
      ))}
    </div>
  );
}

export default function UsagePage() {
  const [data, setData] = useState<UsagePeriod[]>([]);
  const [err, setErr] = useState("");

  useEffect(() => {
    dashboard.usage(12).then((d) => setData(d.reverse())).catch((e) => setErr(e.message));
  }, []);

  const totalMinutes = data.reduce((s, d) => s + d.minutes_used, 0);
  const totalCost = data.reduce((s, d) => s + d.total_cost_usd, 0);
  const totalSessions = data.reduce((s, d) => s + d.session_count, 0);
  const totalTurns = data.reduce((s, d) => s + d.turn_count, 0);

  return (
    <Shell>
      <h1 className="page-title">Usage</h1>
      {err && <div style={{ color: "var(--red)", marginBottom: 16 }}>{err}</div>}
      <div className="grid-4">
        <div className="card"><div className="card-title">Total Minutes</div><div className="card-value">{totalMinutes.toFixed(0)}</div></div>
        <div className="card"><div className="card-title">Total Cost</div><div className="card-value">${totalCost.toFixed(2)}</div></div>
        <div className="card"><div className="card-title">Sessions</div><div className="card-value">{totalSessions}</div></div>
        <div className="card"><div className="card-title">Total Turns</div><div className="card-value">{totalTurns}</div></div>
      </div>
      {data.length > 0 && (
        <>
          <div className="grid-2">
            <div className="card"><div className="card-title">Minutes Used</div><BarChart data={data} valueKey="minutes_used" color="var(--accent)" /></div>
            <div className="card"><div className="card-title">Cost (USD)</div><BarChart data={data} valueKey="total_cost_usd" color="var(--cyan)" /></div>
          </div>
          <div className="card" style={{ padding: 0 }}>
            <div style={{ padding: "16px 20px", borderBottom: "1px solid var(--border)" }}><div className="card-title" style={{ margin: 0 }}>Monthly Breakdown</div></div>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Period</th><th>Minutes</th><th>Cost</th><th>Sessions</th><th>Turns</th><th>Cost/Min</th></tr></thead>
                <tbody>
                  {[...data].reverse().map((d) => (
                    <tr key={d.period}>
                      <td style={{ fontWeight: 600 }}>{d.period}</td>
                      <td>{d.minutes_used.toFixed(1)}</td>
                      <td>${d.total_cost_usd.toFixed(4)}</td>
                      <td>{d.session_count}</td>
                      <td>{d.turn_count}</td>
                      <td style={{ color: "var(--text-dim)" }}>${d.minutes_used > 0 ? (d.total_cost_usd / d.minutes_used).toFixed(4) : "--"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
      {data.length === 0 && !err && <div className="card" style={{ textAlign: "center", color: "var(--text-muted)", padding: 40 }}>No usage data yet</div>}
    </Shell>
  );
}
