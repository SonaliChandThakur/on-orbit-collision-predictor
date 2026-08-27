"use client";

import { arc, pie } from "d3";
import { useMemo } from "react";

import { RISK_ORDER, riskColour } from "@/lib/format";
import type { RiskLevel } from "@/lib/types";

export function RiskDonut({
  breakdown,
  size = 190,
}: {
  breakdown: Partial<Record<RiskLevel, number>>;
  size?: number;
}) {
  const data = RISK_ORDER.map((level) => ({ level, value: breakdown[level] ?? 0 })).filter(
    (entry) => entry.value > 0,
  );
  const total = data.reduce((sum, entry) => sum + entry.value, 0);

  const radius = size / 2;
  const arcs = useMemo(() => {
    const layout = pie<{ level: RiskLevel; value: number }>()
      .value((entry) => entry.value)
      .sort(null);
    const generator = arc<ReturnType<typeof layout>[number]>()
      .innerRadius(radius * 0.62)
      .outerRadius(radius * 0.95)
      .padAngle(0.02)
      .cornerRadius(2);

    return layout(data).map((slice) => ({
      level: slice.data.level,
      value: slice.data.value,
      path: generator(slice) ?? "",
    }));
  }, [data, radius]);

  if (!total) {
    return (
      <p className="px-5 py-10 text-center text-sm text-muted">
        No predictions in this window yet.
      </p>
    );
  }

  return (
    <div className="flex flex-wrap items-center justify-center gap-6 px-5 py-4">
      <svg width={size} height={size} role="img" aria-label="Predictions by risk level">
        <g transform={`translate(${radius},${radius})`}>
          {arcs.map((slice) => (
            <path key={slice.level} d={slice.path} fill={riskColour(slice.level)} />
          ))}
          <text textAnchor="middle" y={-2} fill="#e6edf7" fontSize={26} fontWeight={600}>
            {total}
          </text>
          <text textAnchor="middle" y={16} fill="#8494b0" fontSize={11}>
            assessed
          </text>
        </g>
      </svg>

      <ul className="space-y-1.5">
        {arcs.map((slice) => (
          <li key={slice.level} className="flex items-center gap-2.5 text-sm">
            <span
              className="h-2.5 w-2.5 rounded-sm"
              style={{ backgroundColor: riskColour(slice.level) }}
            />
            <span className="w-20 text-muted">{slice.level}</span>
            <span className="mono text-ink">{slice.value}</span>
            <span className="text-xs text-muted">
              {((slice.value / total) * 100).toFixed(0)}%
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
