"use client";
import { useEffect, useState } from "react";
import { isLoggedIn } from "@/lib/api";
import LandingPage from "./(marketing)/landing/page";
import DashboardPage from "./(console)/dashboard/page";

export default function RootPage() {
  const [loggedIn, setLoggedIn] = useState<boolean | null>(null);

  useEffect(() => {
    setLoggedIn(isLoggedIn());
  }, []);

  if (loggedIn === null) return null;
  if (!loggedIn) return <LandingPage />;
  return <DashboardPage />;
}
