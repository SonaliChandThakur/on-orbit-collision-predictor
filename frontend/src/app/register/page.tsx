"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { ErrorNote, Field, Spinner } from "@/components/ui";

export default function RegisterPage() {
  const { register } = useAuth();
  const router = useRouter();

  const [form, setForm] = useState({
    email: "",
    first_name: "",
    last_name: "",
    organization: "",
    password: "",
    password_confirm: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const update = (field: keyof typeof form) => (event: React.ChangeEvent<HTMLInputElement>) =>
    setForm((previous) => ({ ...previous, [field]: event.target.value }));

  const mismatch =
    form.password_confirm.length > 0 && form.password !== form.password_confirm;

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await register(form);
      router.push("/dashboard");
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.detail
          : "Could not reach the API. Is the Django server running on port 8000?",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-lg items-center px-4 py-10">
      <div className="panel w-full animate-fade-in p-6 sm:p-8">
        <h1 className="text-lg font-semibold">Create an account</h1>
        <p className="mt-1 text-sm text-muted">
          New accounts are provisioned as analysts. An administrator can change your role later.
        </p>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <ErrorNote message={error} />

          <Field label="Email">
            <input
              type="email"
              required
              autoComplete="email"
              className="input"
              value={form.email}
              onChange={update("email")}
            />
          </Field>

          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="First name">
              <input className="input" value={form.first_name} onChange={update("first_name")} />
            </Field>
            <Field label="Last name">
              <input className="input" value={form.last_name} onChange={update("last_name")} />
            </Field>
          </div>

          <Field label="Organization">
            <input
              className="input"
              value={form.organization}
              onChange={update("organization")}
              placeholder="Canadian Space Agency"
            />
          </Field>

          <Field label="Password" hint="At least 8 characters, and not a common password.">
            <input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              className="input"
              value={form.password}
              onChange={update("password")}
            />
          </Field>

          <Field label="Confirm password" error={mismatch ? "Passwords do not match." : undefined}>
            <input
              type="password"
              required
              autoComplete="new-password"
              className="input"
              value={form.password_confirm}
              onChange={update("password_confirm")}
            />
          </Field>

          <button type="submit" disabled={submitting || mismatch} className="btn-primary w-full">
            {submitting && <Spinner className="border-void/40 border-t-void" />}
            {submitting ? "Creating account…" : "Create account"}
          </button>
        </form>

        <p className="mt-5 text-center text-sm text-muted">
          Already registered?{" "}
          <Link href="/login" className="text-accent hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
