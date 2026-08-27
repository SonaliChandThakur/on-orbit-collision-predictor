"use client";

import Link from "next/link";
import type { ReactNode } from "react";

export function StatCard({
  label,
  value,
  hint,
  accent,
  href,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  accent?: string;
  href?: string;
}) {
  const content = (
    <div className="panel h-full px-5 py-4 transition-colors hover:border-accent/40">
      <p className="text-xs font-medium uppercase tracking-wider text-muted">{label}</p>
      <p className="mt-2 text-2xl font-semibold" style={accent ? { color: accent } : undefined}>
        {value}
      </p>
      {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
    </div>
  );

  return href ? (
    <Link href={href} className="block h-full">
      {content}
    </Link>
  ) : (
    content
  );
}
