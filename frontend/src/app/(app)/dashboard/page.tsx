"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { RiskDonut, TimelineChart } from "@/components/charts";
import {
  EmptyState,
  ErrorNote,
  LoadingBlock,
  Panel,
  RiskBadge,
  StatCard,
} from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import {
  formatDistance,
  formatLeadTime,
  formatProbabilityPlain,
  riskColour,
} from "@/lib/format";
import type { Dashboard } from "@/lib/types";

const WINDOWS = [7, 14, 30];

export default function DashboardPage() {
  const [data, setData] = useState<Dashboard | null>(null);
  const [days, setDays] = useState(7);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  // State is only touched after an await, so the effect never cascades a render,
  // and `cancelled` stops a slow response for an old window from overwriting a
  // newer one when the user switches windows quickly.
  useEffect(() => {
    let cancelled = false;

    void (async () => {
      try {
        const next = await api.dashboard(days);
        if (cancelled) return;
        setData(next);
        setError(null);
      } catch (caught) {
        if (cancelled) return;
        setError(caught instanceof ApiError ? caught.detail : "Could not load the dashboard.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [days]);

  const actionable =
    (data?.risk_breakdown.CRITICAL ?? 0) + (data?.risk_breakdown.HIGH ?? 0);

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Conjunction overview</h1>
          <p className="mt-1 text-sm text-muted">
            Screened close approaches for the next {days} days.
          </p>
        </div>
        <div className="flex gap-1.5">
          {WINDOWS.map((option) => (
            <button
              key={option}
              type="button"
              onClick={() => {
                // Setting the pending flag here (a user event) rather than in
                // the effect keeps the loading indicator without a cascading
                // render on mount.
                setLoading(true);
                setDays(option);
              }}
              className={`rounded-lg px-3 py-1.5 text-sm transition-colors ${
                days === option ? "bg-accent/20 text-accent" : "text-muted hover:bg-hull/50"
              }`}
            >
              {option}d
            </button>
          ))}
        </div>
      </header>

      <ErrorNote message={error} />

      {loading && !data ? (
        <Panel>
          <LoadingBlock label="Loading conjunction data" />
        </Panel>
      ) : data ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Upcoming conjunctions"
              value={data.totals.upcoming_conjunctions}
              hint={`within ${days} days`}
              href="/conjunctions"
            />
            <StatCard
              label="Requires action"
              value={actionable}
              hint="Pc at or above 1e-4"
              accent={actionable > 0 ? riskColour("HIGH") : undefined}
              href="/conjunctions?risk=HIGH"
            />
            <StatCard
              label="Assessments run"
              value={data.totals.predictions}
              hint="all time"
            />
            <StatCard label="Reports" value={data.totals.reports} href="/reports" />
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Panel title="Conjunctions per day" className="lg:col-span-2">
              <TimelineChart data={data.timeline} />
            </Panel>

            <Panel title="Risk mix · last 30 days">
              <RiskDonut breakdown={data.risk_breakdown} />
            </Panel>
          </div>

          <Panel
            title="Next close approaches"
            actions={
              <Link href="/conjunctions" className="text-xs text-accent hover:underline">
                View all
              </Link>
            }
          >
            {data.upcoming.length === 0 ? (
              <EmptyState
                title="No conjunctions in this window"
                description="Ingest CDMs through /api/cdms/create/ or widen the look-ahead window."
              />
            ) : (
              <div className="table-wrap">
                <table className="w-full">
                  <thead>
                    <tr>
                      <th className="th">Primary</th>
                      <th className="th">Secondary</th>
                      <th className="th">TCA</th>
                      <th className="th">Miss</th>
                      <th className="th">Pc</th>
                      <th className="th">Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.upcoming.slice(0, 10).map((cdm) => (
                      <tr key={cdm.id} className="row">
                        <td className="td">
                          <Link href={`/conjunctions/${cdm.id}`} className="hover:text-accent">
                            {cdm.sat1_object_name || cdm.sat1_object_designator || "—"}
                          </Link>
                        </td>
                        <td className="td text-muted">
                          {cdm.sat2_object_name || cdm.sat2_object_designator || "—"}
                        </td>
                        <td className="td">{formatLeadTime(cdm.tca)}</td>
                        <td className="td mono">{formatDistance(cdm.miss_distance_km)}</td>
                        <td className="td mono">
                          {formatProbabilityPlain(cdm.latest_probability)}
                        </td>
                        <td className="td">
                          <RiskBadge level={cdm.latest_risk_level} size="sm" />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title="Recent assessments">
            {data.recent_predictions.length === 0 ? (
              <EmptyState
                title="Nothing assessed yet"
                description="Open a conjunction and run the collision engine to see results here."
              />
            ) : (
              <ul className="divide-y divide-hull/60">
                {data.recent_predictions.slice(0, 8).map((prediction) => (
                  <li key={prediction.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                    <RiskBadge level={prediction.risk_level} size="sm" />
                    <Link
                      href={`/conjunctions/${prediction.cdm}`}
                      className="text-sm hover:text-accent"
                    >
                      {prediction.primary_name || "Primary"} ·{" "}
                      <span className="text-muted">{prediction.secondary_name || "Secondary"}</span>
                    </Link>
                    <span className="mono ml-auto text-xs text-muted">
                      Pc {formatProbabilityPlain(prediction.probability)}
                    </span>
                    <span className="text-xs text-muted">{formatLeadTime(prediction.tca)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </>
      ) : null}
    </div>
  );
}
