"use client";

import { formatProbabilityPlain } from "@/lib/format";

/**
 * A probability rendered against the operational thresholds it will be judged
 * by. The bar is log-scaled from 1e-9 to 1e-2, which is the range decisions are
 * actually made in - a linear scale would put every value at zero.
 */
export function ProbabilityScale({ value }: { value: number }) {
  const min = -9;
  const max = -2;
  const clamped = Math.min(Math.max(value > 0 ? Math.log10(value) : min, min), max);
  const position = ((clamped - min) / (max - min)) * 100;

  const markers = [
    { exponent: -5, label: "1e-5" },
    { exponent: -4, label: "1e-4" },
    { exponent: -3, label: "1e-3" },
  ];

  return (
    <div className="w-full">
      <div className="relative h-2 rounded-full bg-gradient-to-r from-risk-none via-risk-medium to-risk-critical">
        {markers.map((marker) => (
          <span
            key={marker.exponent}
            className="absolute top-1/2 h-3.5 w-px -translate-y-1/2 bg-void/70"
            style={{ left: `${((marker.exponent - min) / (max - min)) * 100}%` }}
          />
        ))}
        <span
          className="absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-void bg-ink shadow"
          style={{ left: `${position}%` }}
          aria-hidden
        />
      </div>
      <div className="relative mt-1 h-4">
        {markers.map((marker) => (
          <span
            key={marker.exponent}
            className="absolute -translate-x-1/2 text-[10px] text-muted"
            style={{ left: `${((marker.exponent - min) / (max - min)) * 100}%` }}
          >
            {marker.label}
          </span>
        ))}
      </div>
      <p className="mono mt-1 text-xs text-muted">
        Pc = {formatProbabilityPlain(value)} · alert threshold 1e-4
      </p>
    </div>
  );
}
