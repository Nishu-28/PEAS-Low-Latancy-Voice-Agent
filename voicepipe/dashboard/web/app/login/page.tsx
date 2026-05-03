"use client";
import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { auth, setToken } from "@/lib/api";
import GoogleButton from "@/components/GoogleButton";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await auth.login(email, password);
      setToken(res.token);
      router.push("/");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-card" style={{ textAlign: "left" }}>
        <div style={{ textAlign: "center", marginBottom: 24 }}>
          <h1 style={{ fontSize: 22, marginBottom: 4 }}>
            <span style={{ color: "var(--accent)" }}>Voice</span>Pipe
          </h1>
          <p style={{ color: "var(--text-dim)", fontSize: 14, margin: 0 }}>
            Sign in to your account
          </p>
        </div>

        <GoogleButton />

        <div className="divider"><div className="divider-line" /><span className="divider-text">or</span><div className="divider-line" /></div>

        <form onSubmit={handleSubmit}>
          <label style={{ fontSize: 13, color: "var(--text-dim)", display: "block", marginBottom: 4 }}>
            Email
          </label>
          <input
            className="input"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@company.com"
            required
            autoFocus
            style={{ marginBottom: 14 }}
          />

          <label style={{ fontSize: 13, color: "var(--text-dim)", display: "block", marginBottom: 4 }}>
            Password
          </label>
          <input
            className="input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
            required
            style={{ marginBottom: 20 }}
          />

          {error && (
            <div style={{ color: "var(--red)", fontSize: 13, marginBottom: 12 }}>{error}</div>
          )}

          <button
            className="btn btn-primary"
            type="submit"
            disabled={loading}
            style={{ width: "100%", justifyContent: "center" }}
          >
            {loading ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <p style={{ textAlign: "center", fontSize: 13, color: "var(--text-dim)", marginTop: 20 }}>
          Don&apos;t have an account?{" "}
          <Link href="/signup">Sign up free</Link>
        </p>
      </div>
    </div>
  );
}
