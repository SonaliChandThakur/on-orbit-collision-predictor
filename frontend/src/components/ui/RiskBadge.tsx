"use client";

import { riskColour } from "@/lib/format";
import type { RiskLevel } from "@/lib/types";

export function RiskBadge({ level, size = "md" }: { level: RiskLevel | null; size?: "sm" | "md" }) {
  const colour = riskColour(level);
  const padding = size === "sm" ? "px-2 py-0.5 text-[10px]" : "px-2.5 py-1 text-[11px]";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full font-semibold uppercase tracking-wider ${padding}`}
      style={{ backgroundColor: `${colour}1f`, color: colour, boxShadow: `inset 0 0 0 1px ${colour}44` }}
    >
      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: colour }} />
      {level ?? "Unassessed"}
    </span>
  );
}
