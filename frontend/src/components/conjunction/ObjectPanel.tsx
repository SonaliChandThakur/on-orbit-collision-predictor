"use client";

/**
 * Catalogue metadata, state vector, and published uncertainty for one
 * object in a conjunction pair.
 */

import { formatNumber, objectTypeLabel } from "@/lib/format";

import { DataRow, Panel } from "@/components/ui";

export function ObjectPanel({
  title,
  name,
  designator,
  internationalDesignator,
  type,
  operator,
  maneuverable,
  frame,
  position,
  velocity,
  covariance,
}: {
  title: string;
  name: string;
  designator: string;
  internationalDesignator: string;
  type: string;
  operator: string;
  maneuverable: string;
  frame: string;
  position: number[];
  velocity: number[];
  covariance: (number | null)[];
}) {
  const [sigmaR, sigmaT, sigmaN] = covariance.map((value) =>
    value && value > 0 ? Math.sqrt(value) : null,
  );

  return (
    <Panel title={title}>
      <dl className="px-5 py-2">
        <DataRow label="Name" value={name || "—"} />
        <DataRow label="Catalog number" value={designator || "—"} />
        <DataRow label="Int'l designator" value={internationalDesignator || "—"} />
        <DataRow label="Type" value={objectTypeLabel(type)} />
        <DataRow label="Operator" value={operator || "—"} />
        <DataRow label="Maneuverable" value={maneuverable || "—"} />
        <DataRow label="Reference frame" value={frame || "—"} />
        <DataRow
          label="Position (km)"
          value={position.map((value) => formatNumber(value, 3)).join(", ")}
        />
        <DataRow
          label="Velocity (km/s)"
          value={velocity.map((value) => formatNumber(value, 5)).join(", ")}
        />
        <DataRow
          label="1σ radial / in-track / cross"
          value={
            sigmaR
              ? `${sigmaR.toFixed(0)} / ${sigmaT?.toFixed(0) ?? "—"} / ${sigmaN?.toFixed(0) ?? "—"} m`
              : "not published"
          }
        />
      </dl>
    </Panel>
  );
}
