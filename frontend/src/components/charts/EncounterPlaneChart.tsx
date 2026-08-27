"use client";

import { scaleLinear } from "d3";
import { useMemo, useState } from "react";

import type { EncounterPlane } from "@/lib/types";

import { covarianceEllipse } from "./geometry";

/**
 * The conjunction as conjunction analysts actually draw it: looking straight
 * down the relative velocity vector, with the primary's hard-body disc at the
 * origin and the secondary's position uncertainty as an ellipse around its
 * expected miss. Collision probability is the share of that ellipse's
 * probability mass that overlaps the disc.
 */
export function EncounterPlaneChart({
  plane,
  hardBodyRadiusM,
  height = 340,
}: {
  plane: EncounterPlane;
  hardBodyRadiusM: number;
  height?: number;
}) {
  const [sigmaShown, setSigmaShown] = useState(3);

  const geometry = useMemo(() => {
    const ellipse = covarianceEllipse(plane.projected_covariance_m2, 1);
    const [missX, missY] = plane.projected_miss_m;
    const missMagnitude = Math.hypot(missX, missY);

    // The view must contain the 3-sigma ellipse, the miss vector, and the disc,
    // with a little headroom so nothing touches the frame.
    const extent =
      Math.max(missMagnitude + 3 * ellipse.semiMajor, 3 * ellipse.semiMajor, hardBodyRadiusM * 4) *
      1.15;

    return { ellipse, missX, missY, missMagnitude, extent };
  }, [plane, hardBodyRadiusM]);

  const size = height;
  const padding = 28;
  const scale = scaleLinear()
    .domain([-geometry.extent, geometry.extent])
    .range([padding, size - padding]);
  const centre = scale(0);
  const pixelsPerMetre = (scale(1) - scale(0)) as number;

  const discRadius = Math.max(hardBodyRadiusM * pixelsPerMetre, 1.5);
  const discIsTiny = hardBodyRadiusM * pixelsPerMetre < 3;

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-1.5">
          {[1, 2, 3].map((value) => (
            <button
              key={value}
              type="button"
              onClick={() => setSigmaShown(value)}
              className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                sigmaShown === value
                  ? "bg-accent/20 text-accent"
                  : "text-muted hover:bg-hull/60 hover:text-ink"
              }`}
            >
              {value}σ
            </button>
          ))}
        </div>
        <p className="mono text-xs text-muted">
          σ<sub>maj</sub> {geometry.ellipse.semiMajor.toFixed(0)} m · σ<sub>min</sub>{" "}
          {geometry.ellipse.semiMinor.toFixed(0)} m
        </p>
      </div>

      <div className="overflow-x-auto">
        <svg
          viewBox={`0 0 ${size} ${size}`}
          className="mx-auto block h-auto w-full max-w-[420px]"
          role="img"
          aria-label={`Encounter plane: ${geometry.missMagnitude.toFixed(0)} metre miss against a ${geometry.ellipse.semiMajor.toFixed(0)} metre uncertainty ellipse.`}
        >
          <defs>
            <radialGradient id="ellipse-fill">
              <stop offset="0%" stopColor="#38bdf8" stopOpacity="0.28" />
              <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.06" />
            </radialGradient>
          </defs>

          <rect x={0} y={0} width={size} height={size} rx={10} fill="#0b1120" />

          {/* Axes through the primary object. */}
          <line x1={padding} y1={centre} x2={size - padding} y2={centre} stroke="#1e2942" />
          <line x1={centre} y1={padding} x2={centre} y2={size - padding} stroke="#1e2942" />

          {/* Uncertainty ellipses, faintest outermost. */}
          {[3, 2, 1]
            .filter((value) => value <= sigmaShown)
            .map((value) => {
              const ellipse = covarianceEllipse(plane.projected_covariance_m2, value);
              return (
                <ellipse
                  key={value}
                  cx={scale(geometry.missX)}
                  cy={scale(-geometry.missY)}
                  rx={Math.max(ellipse.semiMajor * pixelsPerMetre, 0.5)}
                  ry={Math.max(ellipse.semiMinor * pixelsPerMetre, 0.5)}
                  transform={`rotate(${-ellipse.angleDeg} ${scale(geometry.missX)} ${scale(-geometry.missY)})`}
                  fill={value === 1 ? "url(#ellipse-fill)" : "none"}
                  stroke="#38bdf8"
                  strokeOpacity={value === 1 ? 0.85 : 0.35}
                  strokeDasharray={value === 1 ? undefined : "4 4"}
                />
              );
            })}

          {/* Miss vector from the primary to the secondary's expected position. */}
          <line
            x1={centre}
            y1={centre}
            x2={scale(geometry.missX)}
            y2={scale(-geometry.missY)}
            stroke="#facc15"
            strokeWidth={1.5}
            strokeDasharray="3 3"
          />

          {/* Combined hard-body disc: a collision is the relative position
              landing anywhere inside this circle. */}
          <circle cx={centre} cy={centre} r={discRadius} fill="#f43f5e" fillOpacity={0.9} />
          {discIsTiny && (
            <circle
              cx={centre}
              cy={centre}
              r={9}
              fill="none"
              stroke="#f43f5e"
              strokeOpacity={0.45}
              strokeDasharray="2 3"
            />
          )}

          {/* Secondary's expected position. */}
          <circle
            cx={scale(geometry.missX)}
            cy={scale(-geometry.missY)}
            r={3.5}
            fill="#e6edf7"
          />

          <text x={padding} y={size - 8} fill="#8494b0" fontSize={10}>
            {(geometry.extent / 1000).toFixed(2)} km half-width
          </text>
        </svg>
      </div>

      <ul className="grid gap-1.5 text-xs text-muted sm:grid-cols-2">
        <li className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-risk-critical" />
          Hard-body disc, {hardBodyRadiusM.toFixed(1)} m
        </li>
        <li className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-ink" />
          Secondary, {geometry.missMagnitude.toFixed(0)} m away
        </li>
        <li className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-accent" />
          Position uncertainty, {sigmaShown}σ
        </li>
        <li className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-risk-medium" />
          Miss vector · {plane.mahalanobis_distance.toFixed(2)}σ Mahalanobis
        </li>
      </ul>

      {discIsTiny && (
        <p className="text-xs leading-relaxed text-muted">
          The hard-body disc is drawn at true scale and is far smaller than the uncertainty
          ellipse — which is exactly why the probability is small. The dashed ring marks its
          location.
        </p>
      )}
    </div>
  );
}
