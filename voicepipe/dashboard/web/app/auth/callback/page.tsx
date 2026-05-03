"use client";
import { Suspense, useEffect } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { setToken } from "@/lib/api";

function CallbackHandler() {
  const router = useRouter();
  const params = useSearchParams();

  useEffect(() => {
    const token = params.get("token");
    if (token) {
      setToken(token);
      router.push("/quickstart");
    } else {
      router.push("/login?error=oauth_failed");
    }
  }, [params, router]);

  return (
    <div className="login-wrap">
      <div className="login-card" style={{ textAlign: "center" }}>
        <h1 style={{ fontSize: 18 }}>Signing you in...</h1>
        <p style={{ color: "var(--text-dim)", fontSize: 14 }}>Please wait</p>
      </div>
    </div>
  );
}

export default function AuthCallbackPage() {
  return (
    <Suspense fallback={
      <div className="login-wrap">
        <div className="login-card" style={{ textAlign: "center" }}>
          <h1 style={{ fontSize: 18 }}>Loading...</h1>
        </div>
      </div>
    }>
      <CallbackHandler />
    </Suspense>
  );
}
