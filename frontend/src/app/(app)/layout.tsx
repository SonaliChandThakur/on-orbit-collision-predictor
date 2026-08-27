"use client";

import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";

import Nav from "@/components/layout/Nav";
import { LoadingBlock } from "@/components/ui";
import { useAuth } from "@/lib/auth";

/**
 * Shell for every signed-in route. The guard runs client-side because the JWT
 * lives in localStorage; the API is the real authority and rejects anything
 * unauthenticated regardless of what the browser renders.
 */
export default function AppLayout({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [user, loading, router]);

  if (loading || !user) {
    return (
      <main className="flex min-h-screen items-center justify-center">
        <LoadingBlock label="Authenticating" />
      </main>
    );
  }

  return (
    <div className="min-h-screen">
      <Nav />
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 sm:py-8">{children}</main>
    </div>
  );
}
