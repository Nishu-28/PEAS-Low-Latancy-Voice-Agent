"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Shell from "@/components/Shell";
import { plans, auth, PlanInfo, AuthResponse, isLoggedIn } from "@/lib/api";

const PLAN_FEATURES: Record<string, string[]> = {
  free: [
    "100 minutes / month",
    "2 concurrent sessions",
    "All 15 providers",
    "9 Indian languages",
    "Community support",
  ],
  starter: [
    "1,000 minutes / month",
    "5 concurrent sessions",
    "All 15 providers",
    "9 Indian languages",
    "Webhook events",
    "Email support",
  ],
  pro: [
    "5,000 minutes / month",
    "10 concurrent sessions",
    "All 15 providers",
    "9 Indian languages",
    "Webhook events",
    "Priority support",
    "Custom voices",
  ],
  enterprise: [
    "Unlimited minutes",
    "100 concurrent sessions",
    "All 15 providers",
    "9 Indian languages",
    "Webhook events",
    "Dedicated support",
    "Custom voices",
    "On-premise deployment",
    "SLA guarantee",
    "BYOK (bring your own keys)",
  ],
};

export default function PlansPage() {
  const router = useRouter();
  const [planList, setPlanList] = useState<PlanInfo[]>([]);
  const [me, setMe] = useState<AuthResponse | null>(null);
  const [changing, setChanging] = useState("");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (!isLoggedIn()) { router.push("/login"); return; }
    plans.list().then(setPlanList).catch(() => {});
    auth.me().then(setMe).catch(() => {});
  }, []);

  async function selectPlan(plan: string) {
    if (plan === "enterprise") {
      setMsg("Contact sales@voicepipe.io for enterprise pricing.");
      return;
    }
    setChanging(plan);
    setMsg("");
    try {
      await plans.change(plan);
      setMe((m) => m ? { ...m, plan } : m);
      setMsg(`Switched to ${plan} plan`);
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setChanging("");
    }
  }

  const currentPlan = me?.plan || "free";

  return (
    <Shell>
      <h1 className="page-title">Plans & Billing</h1>

      {msg && (
        <div style={{ color: msg.includes("Contact") ? "var(--yellow)" : "var(--green)", fontSize: 14, marginBottom: 16 }}>
          {msg}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 16, marginBottom: 32 }}>
        {planList.map((p) => {
          const isCurrent = p.plan === currentPlan;
          const features = PLAN_FEATURES[p.plan] || [];
          return (
            <div
              key={p.plan}
              className="card"
              style={{
                borderColor: isCurrent ? "var(--accent)" : "var(--border)",
                borderWidth: isCurrent ? 2 : 1,
                position: "relative",
              }}
            >
              {isCurrent && (
                <div style={{
                  position: "absolute", top: -10, left: "50%", transform: "translateX(-50%)",
                  background: "var(--accent)", color: "#fff", fontSize: 11, fontWeight: 700,
                  padding: "2px 12px", borderRadius: 10,
                }}>
                  CURRENT
                </div>
              )}

              <div style={{ textTransform: "capitalize", fontWeight: 700, fontSize: 18, marginBottom: 4 }}>
                {p.plan}
              </div>
              <div style={{ fontSize: 28, fontWeight: 700, marginBottom: 4 }}>
                {p.price_usd === 0 ? (p.plan === "enterprise" ? "Custom" : "Free") : `$${p.price_usd}`}
                {p.price_usd > 0 && <span style={{ fontSize: 14, color: "var(--text-dim)", fontWeight: 400 }}>/mo</span>}
              </div>
              <div style={{ color: "var(--text-dim)", fontSize: 13, marginBottom: 16 }}>
                {p.max_minutes_per_month >= 999999 ? "Unlimited" : `${p.max_minutes_per_month.toLocaleString()} min/mo`}
              </div>

              <ul style={{ listStyle: "none", padding: 0, margin: "0 0 20px", fontSize: 13 }}>
                {features.map((f) => (
                  <li key={f} style={{ padding: "4px 0", color: "var(--text-dim)" }}>
                    <span style={{ color: "var(--green)", marginRight: 8 }}>&#10003;</span>{f}
                  </li>
                ))}
              </ul>

              {!isCurrent && (
                <button
                  className={`btn ${p.plan === "enterprise" ? "btn-ghost" : "btn-primary"}`}
                  style={{ width: "100%", justifyContent: "center" }}
                  onClick={() => selectPlan(p.plan)}
                  disabled={changing === p.plan}
                >
                  {p.plan === "enterprise"
                    ? "Contact Sales"
                    : changing === p.plan
                      ? "Switching..."
                      : p.price_usd > (planList.find((x) => x.plan === currentPlan)?.price_usd || 0)
                        ? "Upgrade"
                        : "Downgrade"}
                </button>
              )}
            </div>
          );
        })}
      </div>

      <div className="card">
        <div className="card-title">Overage Pricing</div>
        <p style={{ color: "var(--text-dim)", fontSize: 13, marginTop: 8, lineHeight: 1.7 }}>
          If you exceed your plan&apos;s monthly minutes, additional usage is billed at <strong>$0.05/minute</strong>.
          You&apos;ll receive an alert at 80% and 100% of your limit. Sessions are never interrupted mid-conversation.
        </p>
      </div>
    </Shell>
  );
}
