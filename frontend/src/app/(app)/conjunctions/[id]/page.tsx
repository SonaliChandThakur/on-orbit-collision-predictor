"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { EncounterPlaneChart, ProbabilityComparison } from "@/components/charts";
import { ObjectPanel, SummaryTile } from "@/components/conjunction";
import {
  DataRow,
  EmptyState,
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
  formatDateTime,
  formatDays,
  formatDistance,
  formatLeadTime,
  formatNumber,
  formatProbabilityPlain,
  formatSpeed,
  objectTypeLabel,
  riskColour,
} from "@/lib/format";
import type { Cdm, OrbitTracks, Prediction } from "@/lib/types";

// three.js reaches for `window` at module scope, so the viewer can only be
// loaded in the browser.
const OrbitViewer = dynamic(() => import("@/components/orbit/OrbitViewer"), {
  ssr: false,
  loading: () => <LoadingBlock label="Building 3D scene" />,
});

export default function ConjunctionDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const canWrite = useCanWrite();
  const id = Number(params.id);

  const [cdm, setCdm] = useState<Cdm | null>(null);
  const [predictions, setPredictions] = useState<Prediction[]>([]);
  const [tracks, setTracks] = useState<OrbitTracks | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      if (!Number.isFinite(id)) {
        if (!cancelled) setLoading(false);
        return;
      }
      try {
        const [cdmData, predictionData, trackData] = await Promise.all([
          api.cdm(id),
          api.predictions({ cdm: id, ordering: "-created_at" }),
          api.cdmVisualisation(id),
        ]);
        if (cancelled) return;
        setCdm(cdmData);
        setPredictions(predictionData.results);
        setTracks(trackData);
        setError(null);
      } catch (caught) {
        if (cancelled) return;
        setError(caught instanceof ApiError ? caught.detail : "Could not load this conjunction.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [id]);

  async function runAssessment() {
    setRunning(true);
    setError(null);
    try {
      const prediction = await api.predictCdm(id);
      setPredictions((current) => [prediction, ...current]);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "The assessment failed.");
    } finally {
      setRunning(false);
    }
  }

  async function remove() {
    if (!window.confirm("Delete this CDM and every assessment derived from it?")) return;
    try {
      await api.deleteCdm(id);
      router.push("/conjunctions");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Could not delete this CDM.");
    }
  }

  if (loading && !cdm) {
    return (
      <Panel>
        <LoadingBlock label="Loading conjunction" />
      </Panel>
    );
  }

  if (!cdm) {
    return (
      <>
        <ErrorNote message={error} />
        <Panel>
          <EmptyState
            title="Conjunction not found"
            action={
              <Link href="/conjunctions" className="btn-secondary">
                Back to conjunctions
              </Link>
            }
          />
        </Panel>
      </>
    );
  }

  const latest = predictions[0] ?? null;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href="/conjunctions" className="text-xs text-muted hover:text-accent">
            ← Conjunctions
          </Link>
          <h1 className="mt-1.5 text-xl font-semibold tracking-tight">
            {cdm.sat1_object_name || "Primary"}{" "}
            <span className="text-muted">vs</span>{" "}
            {cdm.sat2_object_name || "Secondary"}
          </h1>
          <p className="mono mt-1 text-xs text-muted">
            {cdm.message_id} · {cdm.originator || "unknown originator"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {latest && <RiskBadge level={latest.risk_level} />}
          {canWrite && (
            <>
              <button
                type="button"
                className="btn-primary"
                onClick={runAssessment}
                disabled={running}
              >
                {running && <Spinner className="border-void/40 border-t-void" />}
                {running ? "Computing…" : latest ? "Re-run assessment" : "Run assessment"}
              </button>
              <button type="button" className="btn-danger" onClick={remove}>
                Delete
              </button>
            </>
          )}
        </div>
      </header>

      <ErrorNote message={error} />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <SummaryTile label="Time of closest approach" value={formatDateTime(cdm.tca)} hint={formatLeadTime(cdm.tca)} />
        <SummaryTile label="Miss distance" value={formatDistance(cdm.miss_distance_km)} hint="reported in the CDM" />
        <SummaryTile
          label="Relative speed"
          value={cdm.relative_speed ? formatSpeed(cdm.relative_speed / 1000) : "—"}
          hint={latest ? `${formatNumber(latest.relative_inclination_deg, 1)}° between planes` : undefined}
        />
        <SummaryTile
          label="Collision probability"
          value={latest ? formatProbabilityPlain(latest.probability) : "Not assessed"}
          hint={latest ? actionLabel(latest.recommended_action) : "Run the engine to compute"}
          accent={latest ? riskColour(latest.risk_level) : undefined}
        />
      </div>

      {latest ? (
        <>
          <div className="grid gap-6 lg:grid-cols-5">
            <Panel title="Assessment" className="lg:col-span-3">
              <div className="space-y-5 px-5 py-4">
                <ProbabilityScale value={latest.probability} />

                <ProbabilityComparison
                  entries={[
                    {
                      label: "Analytic (Foster)",
                      value: latest.analytic_probability,
                      colour: "#38bdf8",
                      note: "2D integral over the hard-body disc",
                    },
                    {
                      label: "Monte Carlo",
                      value: latest.monte_carlo_probability,
                      colour: "#818cf8",
                      note: `±${formatProbabilityPlain(latest.monte_carlo_standard_error)} (1σ)`,
                    },
                    {
                      label: "ML forecast at TCA",
                      value: latest.ml_probability,
                      colour: "#fb923c",
                      note: "predicted risk once tracking converges",
                    },
                    {
                      label: "Max Pc (dilution)",
                      value: latest.maximum_probability,
                      colour: "#f43f5e",
                      note: "worst case over covariance scalings",
                    },
                  ]}
                />

                <div className="rounded-lg border border-hull bg-void/40 p-4">
                  <p className="text-xs uppercase tracking-wider text-muted">
                    Recommended action
                  </p>
                  <p
                    className="mt-1 text-sm font-semibold"
                    style={{ color: riskColour(latest.risk_level) }}
                  >
                    {actionLabel(latest.recommended_action)}
                  </p>
                  <ul className="mt-3 space-y-2">
                    {latest.rationale.map((reason, index) => (
                      <li key={index} className="flex gap-2.5 text-sm leading-relaxed text-muted">
                        <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-muted" />
                        {reason}
                      </li>
                    ))}
                  </ul>
                </div>

                {latest.ml_high_risk_probability !== null && (
                  <div className="flex items-center justify-between gap-4 rounded-lg border border-hull px-4 py-3">
                    <div>
                      <p className="text-sm text-ink">Chance of crossing the 1e-4 threshold</p>
                      <p className="text-xs text-muted">
                        Forecast from the risk-evolution model at {formatDays(latest.time_to_tca_days)}{" "}
                        lead time.
                      </p>
                    </div>
                    <span className="mono text-xl font-semibold text-accent">
                      {(latest.ml_high_risk_probability * 100).toFixed(0)}%
                    </span>
                  </div>
                )}
              </div>
            </Panel>

            <Panel title="Encounter plane" className="lg:col-span-2">
              <div className="px-5 py-4">
                <EncounterPlaneChart
                  plane={latest.encounter_plane}
                  hardBodyRadiusM={latest.hard_body_radius_m}
                />
              </div>
            </Panel>
          </div>

          <div className="grid gap-6 lg:grid-cols-5">
            <Panel title="Orbit geometry" className="lg:col-span-3">
              {tracks ? <OrbitViewer tracks={tracks} /> : <LoadingBlock label="Loading orbits" />}
            </Panel>

            <Panel title="Computation detail" className="lg:col-span-2">
              <dl className="px-5 py-2">
                <DataRow label="Method" value={latest.method === "ENSEMBLE" ? "Analytic + ML" : "Analytic only"} />
                <DataRow label="Model version" value={latest.model_version || "—"} />
                <DataRow label="Combined HBR" value={`${formatNumber(latest.hard_body_radius_m, 1)} m`} />
                <DataRow label="Mahalanobis distance" value={`${formatNumber(latest.mahalanobis_distance, 2)}σ`} />
                <DataRow label="σ major / minor" value={`${formatNumber(latest.encounter_plane.sigma_major_m, 0)} / ${formatNumber(latest.encounter_plane.sigma_minor_m, 0)} m`} />
                <DataRow label="Correlation" value={formatNumber(latest.encounter_plane.correlation, 3)} />
                <DataRow label="Orbital regime" value={latest.orbital_regime || "—"} />
                <DataRow label="Lead time at assessment" value={formatDays(latest.time_to_tca_days)} />
                <DataRow label="Compute time" value={`${formatNumber(latest.compute_ms, 0)} ms`} />
                <DataRow label="Assessed" value={formatDateTime(latest.created_at)} />
              </dl>
            </Panel>
          </div>
        </>
      ) : (
        <Panel title="Assessment">
          <EmptyState
            title="This conjunction has not been assessed"
            description="Run the collision engine to compute the probability, the encounter-plane geometry, and a recommended action."
            action={
              canWrite ? (
                <button type="button" className="btn-primary" onClick={runAssessment} disabled={running}>
                  {running && <Spinner className="border-void/40 border-t-void" />}
                  Run assessment
                </button>
              ) : undefined
            }
          />
        </Panel>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <ObjectPanel
          title="Primary object"
          name={cdm.sat1_object_name}
          designator={cdm.sat1_object_designator}
          internationalDesignator={cdm.sat1_international_designator}
          type={cdm.sat1_object_type}
          operator={cdm.sat1_operator_organization}
          maneuverable={cdm.sat1_maneuverable}
          frame={cdm.sat1_reference_frame}
          position={[cdm.sat1_x, cdm.sat1_y, cdm.sat1_z]}
          velocity={[cdm.sat1_x_dot, cdm.sat1_y_dot, cdm.sat1_z_dot]}
          covariance={[cdm.sat1_cr_r, cdm.sat1_ct_t, cdm.sat1_cn_n]}
        />
        <ObjectPanel
          title="Secondary object"
          name={cdm.sat2_object_name}
          designator={cdm.sat2_object_designator}
          internationalDesignator={cdm.sat2_international_designator}
          type={cdm.sat2_object_type}
          operator={cdm.sat2_operator_organization}
          maneuverable={cdm.sat2_maneuverable}
          frame={cdm.sat2_reference_frame}
          position={[cdm.sat2_x, cdm.sat2_y, cdm.sat2_z]}
          velocity={[cdm.sat2_x_dot, cdm.sat2_y_dot, cdm.sat2_z_dot]}
          covariance={[cdm.sat2_cr_r, cdm.sat2_ct_t, cdm.sat2_cn_n]}
        />
      </div>

      {predictions.length > 1 && (
        <Panel title={`Assessment history (${predictions.length})`}>
          <div className="table-wrap">
            <table className="w-full">
              <thead>
                <tr>
                  <th className="th">Computed</th>
                  <th className="th">Risk</th>
                  <th className="th">Pc</th>
                  <th className="th">Analytic</th>
                  <th className="th">ML forecast</th>
                  <th className="th">Action</th>
                </tr>
              </thead>
              <tbody>
                {predictions.map((prediction) => (
                  <tr key={prediction.id} className="row">
                    <td className="td text-muted">{formatDateTime(prediction.created_at)}</td>
                    <td className="td">
                      <RiskBadge level={prediction.risk_level} size="sm" />
                    </td>
                    <td className="td mono">{formatProbabilityPlain(prediction.probability)}</td>
                    <td className="td mono text-muted">
                      {formatProbabilityPlain(prediction.analytic_probability)}
                    </td>
                    <td className="td mono text-muted">
                      {formatProbabilityPlain(prediction.ml_probability)}
                    </td>
                    <td className="td text-muted">{actionLabel(prediction.recommended_action)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
}
