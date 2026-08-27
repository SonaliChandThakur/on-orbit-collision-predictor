"use client";

import type { ReactNode } from "react";

export function DataRow({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-hull/50 py-2 last:border-0">
      <dt className="text-xs uppercase tracking-wider text-muted">{label}</dt>
      <dd className="mono text-right text-ink">{value}</dd>
    </div>
  );
}
