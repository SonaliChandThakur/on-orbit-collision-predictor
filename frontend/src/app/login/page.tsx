"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ErrorNote, Field, Spinner } from "@/components/ui";

const DEMO_ACCOUNTS = [
  { role: "Administrator", email: "admin@orbitpredictor.ca", password: "AdminPass123!" },
  { role: "Analyst", email: "analyst@orbitpredictor.ca", password: "AnalystPass123!" },
  { role: "Viewer (read-only)", email: "viewer@orbitpredictor.ca", password: "ViewerPass123!" },
];

export default function LoginPage() {
  const { login, user, loading } = useAuth();
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!loading && user) router.replace("/dashboard");
  }, [user, loading, router]);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await login(email, password);
      router.push("/dashboard");
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.status === 401
            ? "Email or password is incorrect."
            : caught.detail
          : "Could not reach the API. Is the Django server running on port 8000?",
      );
    } finally {
      setSubmitting(false);
    }
  }

  // Deliberately not named `useDemo`: a `use` prefix would make React's
  // rules-of-hooks lint treat this plain handler as a hook.
  function applyDemoAccount(account: (typeof DEMO_ACCOUNTS)[number]) {
    setEmail(account.email);
    setPassword(account.password);
    setError(null);
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-5xl items-center px-4 py-10">
      <div className="grid w-full gap-10 md:grid-cols-2 md:items-center">
        <div className="animate-fade-in">
          <div className="mb-5 flex items-center gap-2.5">
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" aria-hidden>
              <circle cx="12" cy="12" r="4.5" fill="#38bdf8" fillOpacity="0.9" />
              <ellipse
                cx="12"
                cy="12"
                rx="10.5"
                ry="4.5"
                stroke="#8494b0"
                strokeWidth="1.2"
                transform="rotate(-28 12 12)"
              />
              <circle cx="20.2" cy="7.6" r="1.6" fill="#fb923c" />
            </svg>
            <span className="text-sm font-semibold uppercase tracking-[0.2em] text-muted">
              Canadian Space Agency
            </span>
          </div>

          <h1 className="text-3xl font-semibold leading-tight tracking-tight sm:text-4xl">
            On-Orbit Collision Predictor
          </h1>
          <p className="mt-4 max-w-md text-sm leading-relaxed text-muted">
            Ingest CCSDS Conjunction Data Messages, compute collision probability from the
            projected covariance, and forecast how the risk will evolve as tracking converges
            on the time of closest approach.
          </p>

          <dl className="mt-7 grid max-w-md grid-cols-3 gap-4 border-t border-hull pt-6">
            <div>
              <dt className="text-xs uppercase tracking-wider text-muted">Method</dt>
              <dd className="mt-1 text-sm text-ink">Foster 2D</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider text-muted">Validated by</dt>
              <dd className="mt-1 text-sm text-ink">Monte Carlo</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wider text-muted">Forecast</dt>
              <dd className="mt-1 text-sm text-ink">Gradient boosting</dd>
            </div>
          </dl>
        </div>

        <div className="panel animate-fade-in p-6 sm:p-8">
          <h2 className="text-lg font-semibold">Sign in</h2>
          <p className="mt-1 text-sm text-muted">Use your operator account to continue.</p>

          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            <ErrorNote message={error} />

            <Field label="Email">
              <input
                type="email"
                required
                autoComplete="email"
                className="input"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="analyst@orbitpredictor.ca"
              />
            </Field>

            <Field label="Password">
              <input
                type="password"
                required
                autoComplete="current-password"
                className="input"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="••••••••"
              />
            </Field>

            <button type="submit" disabled={submitting} className="btn-primary w-full">
              {submitting && <Spinner className="border-void/40 border-t-void" />}
              {submitting ? "Signing in…" : "Sign in"}
            </button>
          </form>

          <p className="mt-5 text-center text-sm text-muted">
            No account?{" "}
            <Link href="/register" className="text-accent hover:underline">
              Register
            </Link>
          </p>

          <div className="mt-6 border-t border-hull pt-5">
            <p className="text-xs uppercase tracking-wider text-muted">Demo accounts</p>
            <div className="mt-2.5 space-y-1.5">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.email}
                  type="button"
                  onClick={() => applyDemoAccount(account)}
                  className="flex w-full items-center justify-between rounded-lg border border-hull px-3 py-2 text-left text-xs transition-colors hover:border-accent/50"
                >
                  <span className="text-ink">{account.role}</span>
                  <span className="mono text-muted">{account.email}</span>
                </button>
              ))}
            </div>
            <p className="mt-2.5 text-xs text-muted">
              Seeded by <code className="mono">npm run seed</code>.
            </p>
          </div>
        </div>
      </div>
    </main>
  );
}
