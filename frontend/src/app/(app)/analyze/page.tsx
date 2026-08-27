"use client";

import dynamic from "next/dynamic";
import { useState } from "react";

import { EncounterPlaneChart, ProbabilityComparison } from "@/components/charts";
import { StateVectorEditor, type ObjectForm } from "@/components/conjunction";
import {
  DataRow,
  ErrorNote,
  LoadingBlock,
  Panel,
  ProbabilityScale,
  RiskBadge,
  Spinner,
} from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useCanWrite } from "@/lib/auth";
import {
  actionLabel,
  formatDays,
  formatDistance,
  formatNumber,
  formatProbabilityPlain,
  formatSpeed,
  riskColour,
} from "@/lib/format";
import type { AdhocResult } from "@/lib/types";

const OrbitViewer = dynamic(() => import("@/components/orbit/OrbitViewer"), {
  ssr: false,
  loading: () => <LoadingBlock label="Building 3D scene" />,
});

const DEFAULT_PRIMARY: ObjectForm = {
  object_name: "RADARSAT-2",
  object_type: "PAYLOAD",
  maneuverable: true,
  position: ["7000.000", "0.000", "0.000"],
  velocity: ["0.00000", "7.54600", "0.00000"],
  sigma_r: "50",
  sigma_t: "200",
  sigma_n: "60",
  radius_m: "5",
};

const DEFAULT_SECONDARY: ObjectForm = {
  object_name: "COSMOS 2251 DEB",
  object_type: "DEBRIS",
  maneuverable: false,
  position: ["7000.200", "0.000", "0.000"],
  velocity: ["0.00000", "0.00000", "7.54600"],
  sigma_r: "150",
  sigma_t: "600",
  sigma_n: "180",
  radius_m: "0.5",
};

/** Sigma values (metres) become the diagonal of the RTN covariance in m^2. */
function toPayload(form: ObjectForm) {
  const sigma = (value: string) => {
    const parsed = Number(value);
    return Number.isFinite(parsed) && parsed > 0 ? parsed ** 2 : null;
  };

  return {
    object_name: form.object_name,
    object_type: form.object_type,
    maneuverable: form.maneuverable,
    radius_m: Number(form.radius_m) || null,
    position_km: form.position.map(Number),
    velocity_km_s: form.velocity.map(Number),
    cr_r: sigma(form.sigma_r),
    ct_t: sigma(form.sigma_t),
    cn_n: sigma(form.sigma_n),
  };
}

export default function AnalyzePage() {
  const canWrite = useCanWrite();

  const [primary, setPrimary] = useState(DEFAULT_PRIMARY);
  const [secondary, setSecondary] = useState(DEFAULT_SECONDARY);
  const [leadDays, setLeadDays] = useState("3");
  const [result, setResult] = useState<AdhocResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);

  async function run() {
    setRunning(true);
    setError(null);
    try {
      const lead = Math.max(Number(leadDays) || 0.1, 0.01);
      const tca = new Date(Date.now() + lead * 86_400_000).toISOString();

      setResult(
        await api.adhocPrediction({
          tca,
          primary: toPayload(primary),
          secondary: toPayload(secondary),
        }),
      );
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "The assessment failed.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">What-if analysis</h1>
        <p className="mt-1 max-w-2xl text-sm text-muted">
          Assess a conjunction directly from two state vectors, without storing a CDM. Useful for
          sensitivity checks — widen the covariance or shrink the miss distance and watch the
          probability respond.
        </p>
      </header>

      <ErrorNote message={error} />

      <div className="grid gap-6 lg:grid-cols-2">
        <StateVectorEditor title="Primary" form={primary} onChange={setPrimary} accent="#38bdf8" />
        <StateVectorEditor title="Secondary" form={secondary} onChange={setSecondary} accent="#fb923c" />
      </div>

      <Panel>
        <div className="flex flex-wrap items-end gap-4 px-5 py-4">
          <label className="block">
            <span className="label">Lead time to TCA (days)</span>
            <input
              className="input w-40"
              type="number"
              min="0.01"
              step="0.5"
              value={leadDays}
              onChange={(event) => setLeadDays(event.target.value)}
            />
          </label>
          <p className="mb-2 max-w-md text-xs text-muted">
            Lead time feeds the risk-evolution model: the same geometry seven days out and six
            hours out carry very different forecasts.
          </p>
          <button
            type="button"
            className="btn-primary ml-auto"
            onClick={run}
            disabled={running || !canWrite}
          >
            {running && <Spinner className="border-void/40 border-t-void" />}
            {running ? "Computing…" : "Assess conjunction"}
          </button>
        </div>
        {!canWrite && (
          <p className="border-t border-hull px-5 py-3 text-xs text-muted">
            Your account is read-only, so assessments cannot be run.
          </p>
        )}
      </Panel>

      {result && (
        <>
          <div className="grid gap-6 lg:grid-cols-5">
            <Panel
              title="Result"
              className="lg:col-span-3"
              actions={<RiskBadge level={result.risk_level} />}
            >
              <div className="space-y-5 px-5 py-4">
                <ProbabilityScale value={result.probability} />

                <ProbabilityComparison
                  entries={[
                    { label: "Analytic (Foster)", value: result.analytic_probability, colour: "#38bdf8" },
                    { label: "Monte Carlo", value: result.monte_carlo_probability, colour: "#818cf8" },
                    { label: "ML forecast at TCA", value: result.ml_probability, colour: "#fb923c" },
                    { label: "Max Pc (dilution)", value: result.maximum_probability, colour: "#f43f5e" },
                  ]}
                />

                <div className="rounded-lg border border-hull bg-void/40 p-4">
                  <p className="text-xs uppercase tracking-wider text-muted">Recommended action</p>
                  <p
                    className="mt-1 text-sm font-semibold"
                    style={{ color: riskColour(result.risk_level) }}
                  >
                    {actionLabel(result.recommended_action)}
                  </p>
                  <ul className="mt-3 space-y-2">
                    {result.rationale.map((reason, index) => (
                      <li key={index} className="flex gap-2.5 text-sm leading-relaxed text-muted">
                        <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-muted" />
                        {reason}
                      </li>
                    ))}
                  </ul>
                </div>

                <dl>
                  <DataRow label="Miss distance" value={formatDistance(result.miss_distance_km)} />
                  <DataRow label="Relative speed" value={formatSpeed(result.relative_speed_km_s)} />
                  <DataRow
                    label="Mahalanobis distance"
                    value={`${formatNumber(result.mahalanobis_distance, 2)}σ`}
                  />
                  <DataRow label="Combined HBR" value={`${formatNumber(result.hard_body_radius_m, 1)} m`} />
                  <DataRow label="Regime" value={result.orbital_regime} />
                  <DataRow label="Lead time" value={formatDays(result.time_to_tca_days)} />
                  <DataRow
                    label="Model"
                    value={result.model_available ? result.model_version : "analytic only"}
                  />
                  <DataRow label="Compute time" value={`${formatNumber(result.compute_ms, 0)} ms`} />
                </dl>

                {!result.model_available && (
                  <p className="rounded-lg border border-risk-medium/40 bg-risk-medium/10 px-4 py-2.5 text-xs text-risk-medium">
                    No trained model is loaded, so only the analytic probability is shown. Run{" "}
                    <code className="mono">npm run train</code> to enable the
                    risk-evolution forecast.
                  </p>
                )}
              </div>
            </Panel>

            <Panel title="Encounter plane" className="lg:col-span-2">
              <div className="px-5 py-4">
                <EncounterPlaneChart
                  plane={result.encounter_plane}
                  hardBodyRadiusM={result.hard_body_radius_m}
                />
              </div>
            </Panel>
          </div>

          <Panel title="Orbit geometry">
            <OrbitViewer
              tracks={{
                ...result.tracks,
                primary_name: primary.object_name || "Primary",
                secondary_name: secondary.object_name || "Secondary",
              }}
            />
          </Panel>
        </>
      )}
    </div>
  );
}
