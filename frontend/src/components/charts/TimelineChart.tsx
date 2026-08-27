"use client";

import { scaleBand, scaleLinear } from "d3";

export function TimelineChart({
  data,
  height = 180,
}: {
  data: { date: string; conjunctions: number }[];
  height?: number;
}) {
  const width = 640;
  const margin = { top: 12, right: 12, bottom: 26, left: 32 };

  const maxValue = Math.max(1, ...data.map((entry) => entry.conjunctions));

  const x = scaleBand()
    .domain(data.map((entry) => entry.date))
    .range([margin.left, width - margin.right])
    .padding(0.28);

  const y = scaleLinear()
    .domain([0, maxValue])
    .nice(4)
    .range([height - margin.bottom, margin.top]);

  const ticks = y.ticks(4);

  return (
    <div className="overflow-x-auto px-2 py-3">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="h-auto w-full min-w-[420px]"
        role="img"
        aria-label="Conjunctions per day across the look-ahead window"
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={margin.left}
              x2={width - margin.right}
              y1={y(tick)}
              y2={y(tick)}
              stroke="#1e2942"
            />
            <text x={margin.left - 8} y={y(tick) + 3.5} textAnchor="end" fill="#8494b0" fontSize={10}>
              {tick}
            </text>
          </g>
        ))}

        {data.map((entry) => {
          const barHeight = Math.max(y(0) - y(entry.conjunctions), entry.conjunctions > 0 ? 2 : 0);
          return (
            <g key={entry.date}>
              <rect
                x={x(entry.date) ?? 0}
                y={y(entry.conjunctions)}
                width={x.bandwidth()}
                height={barHeight}
                rx={2}
                fill="#38bdf8"
                fillOpacity={0.75}
              >
                <title>
                  {entry.date}: {entry.conjunctions} conjunction
                  {entry.conjunctions === 1 ? "" : "s"}
                </title>
              </rect>
              <text
                x={(x(entry.date) ?? 0) + x.bandwidth() / 2}
                y={height - 8}
                textAnchor="middle"
                fill="#8494b0"
                fontSize={9}
              >
                {entry.date.slice(5)}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
