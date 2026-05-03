"use client";
import { useState } from "react";
import {
  LiveKitRoom,
  RoomAudioRenderer,
  StartAudio,
  useVoiceAssistant,
  BarVisualizer,
  VoiceAssistantControlBar,
} from "@livekit/components-react";

const TOKEN_SERVER = process.env.NEXT_PUBLIC_TOKEN_SERVER || "http://localhost:8000";
const API_KEY = process.env.NEXT_PUBLIC_INTERVIEW_API_KEY || "";

const LANGUAGES: Record<string, string> = {
  en: "English",
  hi: "Hindi",
  ta: "Tamil",
  te: "Telugu",
  kn: "Kannada",
  ml: "Malayalam",
  bn: "Bengali",
  gu: "Gujarati",
  mr: "Marathi",
};

type Conn = { token: string; url: string; session_id: string };

export default function Home() {
  const [form, setForm] = useState({
    candidate_name: "",
    role_context: "Senior Backend Engineer",
    technical_prompt: "Design a URL shortener handling 100k rps with analytics.",
    resume_paste: "",
    language: "en",
  });
  const [conn, setConn] = useState<Conn | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  function update<K extends keyof typeof form>(k: K, v: string) {
    setForm((f) => ({ ...f, [k]: v }));
  }

  async function start() {
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${TOKEN_SERVER}/start-interview`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-API-Key": API_KEY },
        body: JSON.stringify({
          candidate_name: form.candidate_name,
          role_context: form.role_context,
          technical_prompt: form.technical_prompt,
          resume: form.resume_paste ? { freeform: form.resume_paste } : {},
          language: form.language,
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      setConn(await res.json());
    } catch (e: any) {
      setError(e.message || "failed to start");
    } finally {
      setLoading(false);
    }
  }

  if (!conn) {
    return (
      <main style={{ maxWidth: 560, margin: "8vh auto", padding: 24 }}>
        <h1 style={{ fontSize: 28, marginBottom: 6 }}>AI Interview</h1>
        <p style={{ opacity: 0.7, marginTop: 0 }}>
          You'll speak with Alex, an AI interviewer. ~30 minutes. Allow microphone access when prompted.
        </p>
        <Field label="Your name">
          <input style={inputStyle} value={form.candidate_name} onChange={(e) => update("candidate_name", e.target.value)} />
        </Field>
        <Field label="Preferred language">
          <select style={inputStyle} value={form.language} onChange={(e) => update("language", e.target.value)}>
            {Object.entries(LANGUAGES).map(([code, name]) => (
              <option key={code} value={code}>{name}</option>
            ))}
          </select>
        </Field>
        <Field label="Role you're interviewing for">
          <input style={inputStyle} value={form.role_context} onChange={(e) => update("role_context", e.target.value)} />
        </Field>
        <Field label="Technical scenario (interviewer will use this)">
          <textarea style={{ ...inputStyle, minHeight: 70 }} value={form.technical_prompt} onChange={(e) => update("technical_prompt", e.target.value)} />
        </Field>
        <Field label="Resume / background (optional, paste freely)">
          <textarea style={{ ...inputStyle, minHeight: 120 }} value={form.resume_paste} onChange={(e) => update("resume_paste", e.target.value)} />
        </Field>
        {error && <div style={{ color: "#f87171", marginTop: 12, fontSize: 14 }}>{error}</div>}
        <button disabled={!form.candidate_name || loading} onClick={start} style={buttonStyle}>
          {loading ? "Connecting…" : "Start interview"}
        </button>
      </main>
    );
  }

  return (
    <LiveKitRoom token={conn.token} serverUrl={conn.url} connect audio video={false}>
      <InterviewRoom sessionId={conn.session_id} />
      <RoomAudioRenderer />
      <StartAudio label="Click to enable audio" />
    </LiveKitRoom>
  );
}

function InterviewRoom({ sessionId }: { sessionId: string }) {
  const { state, audioTrack } = useVoiceAssistant();
  return (
    <main style={{ maxWidth: 720, margin: "10vh auto", padding: 24, textAlign: "center" }}>
      <div style={{ fontSize: 12, opacity: 0.4 }}>session {sessionId.slice(0, 8)}</div>
      <div style={{ fontSize: 14, opacity: 0.6, margin: "8px 0 16px" }}>Alex is {state}</div>
      <div style={{ height: 200 }}>
        <BarVisualizer state={state} barCount={7} trackRef={audioTrack} />
      </div>
      <div style={{ marginTop: 24 }}>
        <VoiceAssistantControlBar />
      </div>
    </main>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label style={{ display: "block", marginTop: 14, fontSize: 13, opacity: 0.8 }}>
      {label}
      <div style={{ marginTop: 4 }}>{children}</div>
    </label>
  );
}

const inputStyle: React.CSSProperties = {
  width: "100%",
  padding: 10,
  borderRadius: 8,
  border: "1px solid #333",
  background: "#17171f",
  color: "#fff",
  fontFamily: "inherit",
  fontSize: 14,
  boxSizing: "border-box",
};

const buttonStyle: React.CSSProperties = {
  width: "100%",
  padding: 14,
  marginTop: 20,
  borderRadius: 8,
  border: 0,
  background: "#6366f1",
  color: "#fff",
  fontWeight: 600,
  fontSize: 15,
  cursor: "pointer",
};
