"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { isLoggedIn } from "@/lib/api";

const DOCS_NAV = [
  { section: "Getting Started", items: [
    { href: "/docs", label: "Introduction" },
    { href: "/docs/quickstart", label: "Quickstart" },
  ]},
  { section: "SDKs", items: [
    { href: "/docs/sdks", label: "Python SDK" },
    { href: "/docs/sdks#javascript", label: "JavaScript SDK" },
  ]},
  { section: "Guides", items: [
    { href: "/docs/webhooks", label: "Webhooks" },
    { href: "/docs/languages", label: "Languages" },
  ]},
  { section: "Advanced", items: [
    { href: "/docs/advanced", label: "REST API & WebSocket" },
  ]},
];

export default function DocsLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [loggedIn, setLoggedIn] = useState(false);

  useEffect(() => {
    setLoggedIn(isLoggedIn());
  }, []);

  return (
    <>
      <nav className="navbar">
        <div className="navbar-inner">
          <Link href="/" className="navbar-brand"><span>Voice</span>Pipe</Link>
          <div className="navbar-links">
            <Link href="/docs" style={{ color: "var(--accent)", fontWeight: 600 }}>Docs</Link>
            <Link href="/#pricing">Pricing</Link>
          </div>
          <div className="navbar-actions">
            {loggedIn ? (
              <Link href="/" className="btn btn-primary btn-sm">Back to Console</Link>
            ) : (
              <>
                <Link href="/login" className="btn btn-ghost btn-sm">Sign in</Link>
                <Link href="/signup" className="btn btn-primary btn-sm">Start free</Link>
              </>
            )}
          </div>
        </div>
      </nav>

      <div style={{ paddingTop: 64 }}>
        <div className="docs-layout">
          <aside className="docs-sidebar">
            {loggedIn && (
              <Link
                href="/"
                style={{
                  display: "flex", alignItems: "center", gap: 6,
                  padding: "10px 12px", marginBottom: 8,
                  fontSize: 12, color: "var(--text-muted)",
                  borderRadius: "var(--radius-sm)",
                  transition: "all 0.15s",
                }}
              >
                <svg fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5} width="14" height="14">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M10 19l-7-7m0 0l7-7m-7 7h18" />
                </svg>
                Console
              </Link>
            )}
            {DOCS_NAV.map((group) => (
              <div key={group.section}>
                <div className="docs-nav-section">{group.section}</div>
                {group.items.map((item) => (
                  <Link
                    key={item.href}
                    href={item.href}
                    className={`docs-nav-link ${pathname === item.href ? "active" : ""}`}
                  >
                    {item.label}
                  </Link>
                ))}
              </div>
            ))}
          </aside>
          <main className="docs-content">
            {children}
          </main>
        </div>
      </div>
    </>
  );
}
