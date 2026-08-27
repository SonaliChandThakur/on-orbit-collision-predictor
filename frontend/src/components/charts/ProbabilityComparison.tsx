"use client";

import { scaleBand, scaleLog } from "d3";

import { formatProbabilityPlain } from "@/lib/format";

/**
 * The three independent estimates side by side on a log axis. Showing them
 * together is the point: agreement between the analytic integral and Monte Carlo
 * is the evidence that the number is trustworthy, and the gap to the ML forecast
 * is the risk-evolution signal.
 */
export function ProbabilityComparison({
  entries,
  height = 150,
}: {
  entries: { label: string; value: number | null; colour: string; note?: string }[];
  height?: number;
}) {
  const present = entries.filter(
    (entry): entry is { label: string; value: number; colour: string; note?: string } =>
      entry.value !== null && entry.value > 0,
  );

  if (!present.length) {
    return <p className="px-5 py-6 text-sm text-muted">No probability estimates available.</p>;
  }

  const width = 560;
  const margin = { top: 10, right: 92, bottom: 26, left: 118 };

  const minValue = Math.min(...present.map((entry) => entry.value));
  const maxValue = Math.max(...present.map((entry) => entry.value));

  const x = scaleLog()
    // Pad the domain by a decade either side so no bar ends flush with the frame.
    .domain([Math.min(minValue, 1e-9) / 3, Math.max(maxValue, 1e-6) * 3])
    .range([margin.left, width - margin.right]);

  const y = scaleBand()
    .domain(present.map((entry) => entry.label))
    .range([margin.top, height - margin.bottom])
    .padding(0.34);

  return (
    <div className="overflow-x-auto px-2 py-3">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="h-auto w-full min-w-[440px]"
        role="img"
        aria-label="Collision probability estimates compared on a logarithmic scale"
      >
        {/* The 1e-4 alert threshold, drawn wherever it falls in the domain. */}
        {x.domain()[0] < 1e-4 && x.domain()[1] > 1e-4 && (
          <g>
            <line
              x1={x(1e-4)}
              x2={x(1e-4)}
              y1={margin.top - 2}
              y2={height - margin.bottom}
              stroke="#fb923c"
              strokeDasharray="4 3"
            />
            <text x={x(1e-4)} y={height - 10} textAnchor="middle" fill="#fb923c" fontSize={9}>
              alert 1e-4
            </text>
          </g>
        )}

        {present.map((entry) => {
          const barY = y(entry.label) ?? 0;
          return (
            <g key={entry.label}>
              <text x={margin.left - 10} y={barY + y.bandwidth() / 2 + 3.5} textAnchor="end" fill="#8494b0" fontSize={10}>
                {entry.label}
              </text>
              <rect
                x={margin.left}
                y={barY}
                width={Math.max(x(entry.value) - margin.left, 2)}
                height={y.bandwidth()}
                rx={3}
                fill={entry.colour}
                fillOpacity={0.8}
              >
                <title>
                  {entry.label}: {formatProbabilityPlain(entry.value)}
                  {entry.note ? ` (${entry.note})` : ""}
                </title>
              </rect>
              <text
                x={Math.max(x(entry.value), margin.left + 2) + 8}
                y={barY + y.bandwidth() / 2 + 3.5}
                fill="#e6edf7"
                fontSize={10}
                className="mono"
              >
                {formatProbabilityPlain(entry.value)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
