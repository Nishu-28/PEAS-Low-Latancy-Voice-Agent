"use client";
import Link from "next/link";

const FEATURES = [
  { icon: "M13 10V3L4 14h7v7l9-11h-7z", title: "Sub-800ms Latency", desc: "Benchmark-proven response times. Your users won't know they're talking to AI." },
  { icon: "M3 5h12M9 3v2m1.048 9.5A18.022 18.022 0 016.412 9m6.088 9h7M11 21l5-10 5 10M12.751 5C11.783 10.77 8.07 15.61 3 18.129", title: "9 Indian Languages", desc: "Hindi, Tamil, Telugu, Kannada, Malayalam, Bengali, Gujarati, Marathi, English." },
  { icon: "M10 20l4-16m4 4l4 4-4 4M6 16l-4-4 4-4", title: "4 Lines of Code", desc: "Install our SDK, pass your API key and system prompt. We handle everything else." },
  { icon: "M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6m14 0v-6a2 2 0 00-2-2h-2a2 2 0 00-2 2v6m14-10V5a2 2 0 00-2-2h-2a2 2 0 00-2 2v4", title: "Real-time Analytics", desc: "Per-turn latency breakdown, cost tracking, usage dashboard. Know exactly what you're paying." },
  { icon: "M8 9l3 3-3 3m5 0h3M5 20h14a2 2 0 002-2V6a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z", title: "15 Providers", desc: "Deepgram, Groq, Cartesia, ElevenLabs, Azure, Sarvam, and more. We auto-pick the fastest." },
  { icon: "M15 7a2 2 0 012 2m4 0a6 6 0 01-7.743 5.743L11 17H9v2H7v2H4a1 1 0 01-1-1v-2.586a1 1 0 01.293-.707l5.964-5.964A6 6 0 1121 9z", title: "One API Key", desc: "No Deepgram keys. No Groq keys. No Cartesia keys. Just vp_xxx and you're live." },
];

const PLANS = [
  { name: "Free", price: "$0", period: "", minutes: "100 min/mo", sessions: "2 concurrent", features: ["All providers", "9 languages", "Dashboard"], cta: "Start free", featured: false },
  { name: "Starter", price: "$49", period: "/mo", minutes: "1,000 min/mo", sessions: "5 concurrent", features: ["Everything in Free", "Webhooks", "Email support"], cta: "Get started", featured: false },
  { name: "Pro", price: "$199", period: "/mo", minutes: "5,000 min/mo", sessions: "10 concurrent", features: ["Everything in Starter", "Priority support", "Custom voices"], cta: "Go Pro", featured: true },
  { name: "Enterprise", price: "Custom", period: "", minutes: "Unlimited", sessions: "100 concurrent", features: ["Everything in Pro", "On-prem deploy", "SLA guarantee", "BYOK"], cta: "Contact sales", featured: false },
];

function Icon({ d }: { d: string }) {
  return <svg fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5} width="22" height="22"><path strokeLinecap="round" strokeLinejoin="round" d={d} /></svg>;
}

export default function LandingPage() {
  return (
    <>
      {/* Navbar */}
      <nav className="navbar">
        <div className="navbar-inner">
          <Link href="/" className="navbar-brand"><span>Voice</span>Pipe</Link>
          <div className="navbar-links">
            <a href="#features">Features</a>
            <a href="#pricing">Pricing</a>
            <Link href="/docs">Docs</Link>
          </div>
          <div className="navbar-actions">
            <Link href="/login" className="btn btn-ghost btn-sm">Sign in</Link>
            <Link href="/signup" className="btn btn-primary btn-sm">Start free</Link>
          </div>
        </div>
      </nav>

      {/* Hero */}
      <section className="hero">
        <div className="container">
          <div className="hero-badge">
            <span className="dot" /> Sub-800ms voice agents
          </div>
          <h1>Voice AI for<br />every <em>application</em></h1>
          <p>
            Build real-time voice agents in 4 lines of code.
            One API key. 9 Indian languages. Under 800ms response time.
          </p>
          <div className="hero-buttons">
            <Link href="/signup" className="btn btn-primary btn-lg">Start building free</Link>
            <Link href="/docs" className="btn btn-ghost btn-lg">Read the docs</Link>
          </div>
          <div className="hero-stats">
            <div className="hero-stat"><div className="hero-stat-value">&lt;800ms</div><div className="hero-stat-label">Response latency</div></div>
            <div className="hero-stat"><div className="hero-stat-value">15</div><div className="hero-stat-label">AI providers</div></div>
            <div className="hero-stat"><div className="hero-stat-value">9</div><div className="hero-stat-label">Indian languages</div></div>
            <div className="hero-stat"><div className="hero-stat-value">$0.01</div><div className="hero-stat-label">Per minute cost</div></div>
          </div>
        </div>
      </section>

      {/* Code example */}
      <section className="section" style={{ paddingTop: 0 }}>
        <div className="container" style={{ maxWidth: 720 }}>
          <div className="code-block" style={{ fontSize: 14, lineHeight: 1.8 }}>
            <span className="cm">// npm install voicepipe</span>{"\n"}
            <span className="kw">import</span> VoicePipe <span className="kw">from</span> <span className="str">'voicepipe'</span>;{"\n\n"}
            <span className="kw">const</span> agent = VoicePipe({"{"}{"\n"}
            {"  "}apiKey: <span className="str">'vp_xxx'</span>,{"\n"}
            {"  "}systemPrompt: <span className="str">'You are a support agent for Acme Corp.'</span>,{"\n"}
            {"  "}language: <span className="str">'hi'</span>,{"\n"}
            {"}"});{"\n\n"}
            agent.<span className="fn">start</span>(); <span className="cm">// That's it. Mic, AI, speaker - all handled.</span>
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="section" id="features">
        <div className="container">
          <h2 className="section-title">Everything you need</h2>
          <p className="section-sub">We handle STT, LLM, TTS, latency optimization, and infrastructure. You bring the use case.</p>
          <div className="feature-grid">
            {FEATURES.map((f) => (
              <div key={f.title} className="feature-card">
                <div className="feature-icon"><Icon d={f.icon} /></div>
                <h3>{f.title}</h3>
                <p>{f.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* How it works */}
      <section className="section" style={{ background: "var(--bg-subtle)" }}>
        <div className="container">
          <h2 className="section-title">How it works</h2>
          <p className="section-sub">Three steps from zero to live voice agent.</p>
          <div className="grid-3">
            {[
              { step: "1", title: "Sign up", desc: "Create an account and get your API key. No credit card required. Free plan includes 100 minutes." },
              { step: "2", title: "Set your prompt", desc: "Tell the agent what to do: customer support, interview, tutor, sales. Pass it as a system prompt." },
              { step: "3", title: "Go live", desc: "Install our SDK, call start(). Your users speak, the agent responds in real time. We handle everything." },
            ].map((s) => (
              <div key={s.step} className="card">
                <div style={{ width: 36, height: 36, borderRadius: "50%", background: "var(--accent)", color: "#fff", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: "var(--font-heading)", fontWeight: 800, fontSize: 16, marginBottom: 16 }}>
                  {s.step}
                </div>
                <h3 style={{ fontFamily: "var(--font-heading)", fontSize: 18, fontWeight: 700, marginBottom: 8 }}>{s.title}</h3>
                <p style={{ color: "var(--text-secondary)", fontSize: 14, lineHeight: 1.6 }}>{s.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Pricing */}
      <section className="section" id="pricing">
        <div className="container">
          <h2 className="section-title">Simple pricing</h2>
          <p className="section-sub">Start free. Scale as you grow. No hidden fees.</p>
          <div className="pricing-grid">
            {PLANS.map((p) => (
              <div key={p.name} className={`pricing-card ${p.featured ? "featured" : ""}`}>
                {p.featured && <div className="pricing-tag">Most Popular</div>}
                <div style={{ fontFamily: "var(--font-heading)", fontWeight: 700, fontSize: 18, marginBottom: 8 }}>{p.name}</div>
                <div style={{ marginBottom: 4 }}>
                  <span style={{ fontFamily: "var(--font-heading)", fontSize: 36, fontWeight: 800 }}>{p.price}</span>
                  {p.period && <span style={{ color: "var(--text-muted)", fontSize: 14 }}>{p.period}</span>}
                </div>
                <div style={{ color: "var(--text-muted)", fontSize: 13, marginBottom: 20 }}>{p.minutes}</div>
                <ul style={{ listStyle: "none", padding: 0, marginBottom: 24 }}>
                  <li style={{ fontSize: 13, color: "var(--text-secondary)", padding: "4px 0" }}><span style={{ color: "var(--green)", marginRight: 8 }}>&#10003;</span>{p.sessions}</li>
                  {p.features.map((f) => (
                    <li key={f} style={{ fontSize: 13, color: "var(--text-secondary)", padding: "4px 0" }}><span style={{ color: "var(--green)", marginRight: 8 }}>&#10003;</span>{f}</li>
                  ))}
                </ul>
                <Link href="/signup" className={`btn ${p.featured ? "btn-primary" : "btn-ghost"}`} style={{ width: "100%" }}>
                  {p.cta}
                </Link>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="section" style={{ textAlign: "center", background: "radial-gradient(ellipse at 50% 100%, var(--accent-glow) 0%, transparent 50%)" }}>
        <div className="container">
          <h2 style={{ fontFamily: "var(--font-heading)", fontSize: 40, fontWeight: 800, marginBottom: 16, letterSpacing: "-0.03em" }}>Ready to build?</h2>
          <p style={{ color: "var(--text-secondary)", fontSize: 17, marginBottom: 32, maxWidth: 480, margin: "0 auto 32px" }}>
            Get your API key in 30 seconds. No credit card. 100 free minutes.
          </p>
          <Link href="/signup" className="btn btn-primary btn-lg">Create free account</Link>
        </div>
      </section>

      {/* Footer */}
      <footer style={{ borderTop: "1px solid var(--border)", padding: "40px 0" }}>
        <div className="container" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div>
            <div style={{ fontFamily: "var(--font-heading)", fontSize: 16, fontWeight: 700, marginBottom: 4 }}><span style={{ color: "var(--accent)" }}>Voice</span>Pipe</div>
            <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Ultra-low-latency voice AI infrastructure</div>
          </div>
          <div style={{ display: "flex", gap: 24, fontSize: 13, color: "var(--text-muted)" }}>
            <Link href="/docs">Docs</Link>
            <Link href="/login">Console</Link>
            <a href="mailto:support@voicepipe.io">Support</a>
          </div>
        </div>
      </footer>
    </>
  );
}
