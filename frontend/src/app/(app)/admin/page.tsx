"use client";

import { useEffect, useState } from "react";

import { RiskDonut } from "@/components/charts";
import {
  EmptyState,
  ErrorNote,
  LoadingBlock,
  Panel,
  StatCard,
} from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime, formatNumber } from "@/lib/format";
import type { ActivityEntry, AdminMetrics, AdminUser } from "@/lib/types";

const ROLES = ["ADMIN", "ANALYST", "OPERATOR", "VIEWER"];

export default function AdminPage() {
  const { user } = useAuth();

  const [metrics, setMetrics] = useState<AdminMetrics | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [activity, setActivity] = useState<ActivityEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [savingId, setSavingId] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      try {
        const [metricsData, usersData, activityData] = await Promise.all([
          api.adminMetrics(),
          api.adminUsers({ page_size: 50 }),
          api.activity({ page_size: 25 }),
        ]);
        if (cancelled) return;
        setMetrics(metricsData);
        setUsers(usersData.results);
        setActivity(activityData.results);
        setError(null);
      } catch (caught) {
        if (cancelled) return;
        setError(caught instanceof ApiError ? caught.detail : "Could not load admin data.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  async function update(target: AdminUser, payload: { role?: string; is_active?: boolean }) {
    setSavingId(target.id);
    setError(null);
    try {
      const updated = await api.setUserRole(target.id, payload);
      setUsers((current) => current.map((row) => (row.id === updated.id ? updated : row)));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Could not update the user.");
    } finally {
      setSavingId(null);
    }
  }

  if (loading && !metrics) {
    return (
      <Panel>
        <LoadingBlock label="Loading admin console" />
      </Panel>
    );
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-xl font-semibold tracking-tight">Administration</h1>
        <p className="mt-1 text-sm text-muted">
          User management, system health, and the audit trail.
        </p>
      </header>

      <ErrorNote message={error} />

      {metrics && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              label="Users"
              value={metrics.users.total}
              hint={`${metrics.users.active} active · ${metrics.users.new_this_week} new this week`}
            />
            <StatCard
              label="CDMs on file"
              value={metrics.cdms.total}
              hint={`${metrics.cdms.ingested_24h} ingested in 24 h`}
            />
            <StatCard
              label="Assessments"
              value={metrics.predictions.total}
              hint={`${metrics.predictions.last_24h} in the last 24 h`}
            />
            <StatCard
              label="API p95 latency"
              value={`${formatNumber(metrics.api.p95_duration_ms, 0)} ms`}
              hint={`${metrics.api.sample_size} recent requests · ${(
                metrics.api.error_rate * 100
              ).toFixed(1)}% 5xx`}
            />
          </div>

          <div className="grid gap-6 lg:grid-cols-3">
            <Panel title="Assessments by risk level" className="lg:col-span-2">
              <RiskDonut breakdown={metrics.predictions.by_risk_level} />
            </Panel>

            <Panel title="Model status">
              <div className="space-y-3 px-5 py-4 text-sm">
                <div className="flex items-center justify-between">
                  <span className="text-muted">Loaded</span>
                  <span className={metrics.model.available ? "text-accent" : "text-risk-medium"}>
                    {metrics.model.available ? "Yes" : "No"}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted">Version</span>
                  <span className="mono">{metrics.model.version}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted">Trained</span>
                  <span className="mono text-xs">
                    {formatDateTime(metrics.model.metadata?.trained_at)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted">Test MAE</span>
                  <span className="mono">
                    {metrics.model.metadata?.regression
                      ? formatNumber(metrics.model.metadata.regression.mae, 3)
                      : "—"}
                  </span>
                </div>
                <p className="border-t border-hull pt-3 text-xs leading-relaxed text-muted">
                  Retrain with{" "}
                  <code className="mono text-accent">npm run train</code>; the API picks up
                  new artifacts on the next process start.
                </p>
              </div>
            </Panel>
          </div>
        </>
      )}

      <Panel title={`Users (${users.length})`}>
        <div className="table-wrap">
          <table className="w-full">
            <thead>
              <tr>
                <th className="th">Email</th>
                <th className="th">Name</th>
                <th className="th">Organization</th>
                <th className="th">Role</th>
                <th className="th">Assessments</th>
                <th className="th">Reports</th>
                <th className="th">Last login</th>
                <th className="th">Active</th>
              </tr>
            </thead>
            <tbody>
              {users.map((row) => {
                const isSelf = row.id === user?.id;
                return (
                  <tr key={row.id} className="row">
                    <td className="td">
                      {row.email}
                      {isSelf && <span className="ml-2 text-xs text-muted">(you)</span>}
                    </td>
                    <td className="td text-muted">
                      {[row.first_name, row.last_name].filter(Boolean).join(" ") || "—"}
                    </td>
                    <td className="td text-muted">{row.organization || "—"}</td>
                    <td className="td">
                      <select
                        className="input w-32 py-1 text-xs"
                        value={row.role}
                        disabled={savingId === row.id || isSelf}
                        onChange={(event) => void update(row, { role: event.target.value })}
                      >
                        {ROLES.map((role) => (
                          <option key={role} value={role}>
                            {role}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td className="td mono">{row.prediction_count}</td>
                    <td className="td mono">{row.report_count}</td>
                    <td className="td text-muted">{formatDateTime(row.last_login)}</td>
                    <td className="td">
                      <label className="flex cursor-pointer items-center gap-2">
                        <input
                          type="checkbox"
                          className="accent-accent"
                          checked={row.is_active}
                          disabled={savingId === row.id || isSelf}
                          onChange={(event) =>
                            void update(row, { is_active: event.target.checked })
                          }
                        />
                        <span className="text-xs text-muted">
                          {row.is_active ? "Active" : "Disabled"}
                        </span>
                      </label>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="border-t border-hull px-5 py-3 text-xs text-muted">
          Your own role and activation are locked — an administrator cannot remove their own
          access and strand the console.
        </p>
      </Panel>

      <Panel title="Recent activity">
        {activity.length === 0 ? (
          <EmptyState title="No activity recorded yet" />
        ) : (
          <ul className="divide-y divide-hull/60">
            {activity.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-center gap-3 px-5 py-2.5 text-sm">
                <span className="rounded-md bg-hull/60 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-muted">
                  {entry.action}
                </span>
                <span className="text-ink/90">{entry.description || "—"}</span>
                <span className="ml-auto text-xs text-muted">{entry.actor_email}</span>
                <span className="text-xs text-muted">{formatDateTime(entry.created_at)}</span>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
