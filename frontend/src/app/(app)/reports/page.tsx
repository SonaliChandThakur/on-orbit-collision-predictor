"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import {
  EmptyState,
  ErrorNote,
  Field,
  LoadingBlock,
  Panel,
  RiskBadge,
  Spinner,
} from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useAuth, useCanWrite } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";
import type { Prediction, ReportSummary } from "@/lib/types";

export default function ReportsPage() {
  const { user } = useAuth();
  const canWrite = useCanWrite();

  const [reports, setReports] = useState<ReportSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const [reloadToken, setReloadToken] = useState(0);
  const reload = useCallback(() => {
    setLoading(true);
    setReloadToken((token) => token + 1);
  }, []);

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      try {
        const data = await api.reports({ ordering: "-updated_at", page_size: 50 });
        if (cancelled) return;
        setReports(data.results);
        setError(null);
      } catch (caught) {
        if (cancelled) return;
        setError(caught instanceof ApiError ? caught.detail : "Could not load reports.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [reloadToken]);

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Reports</h1>
          <p className="mt-1 text-sm text-muted">
            Saved collections of assessments, with analyst commentary.
          </p>
        </div>
        {canWrite && (
          <button type="button" className="btn-secondary" onClick={() => setCreating((open) => !open)}>
            {creating ? "Cancel" : "New report"}
          </button>
        )}
      </header>

      <ErrorNote message={error} />

      {creating && (
        <CreateReportPanel
          onCreated={() => {
            setCreating(false);
            reload();
          }}
        />
      )}

      <Panel>
        {loading ? (
          <LoadingBlock label="Loading reports" />
        ) : reports.length === 0 ? (
          <EmptyState
            title="No reports yet"
            description="Group related assessments into a report to share findings with the operations team."
          />
        ) : (
          <div className="table-wrap">
            <table className="w-full">
              <thead>
                <tr>
                  <th className="th">Title</th>
                  <th className="th">Status</th>
                  <th className="th">Highest risk</th>
                  <th className="th">Assessments</th>
                  <th className="th">Owner</th>
                  <th className="th">Updated</th>
                </tr>
              </thead>
              <tbody>
                {reports.map((report) => (
                  <tr key={report.id} className="row">
                    <td className="td">
                      <Link href={`/reports/${report.id}`} className="font-medium hover:text-accent">
                        {report.title}
                      </Link>
                      {report.is_shared && (
                        <span className="ml-2 rounded-full border border-hull px-2 py-0.5 text-[10px] uppercase tracking-wider text-muted">
                          Shared
                        </span>
                      )}
                    </td>
                    <td className="td text-muted">{report.status}</td>
                    <td className="td">
                      <RiskBadge level={report.highest_risk} size="sm" />
                    </td>
                    <td className="td mono">{report.prediction_count}</td>
                    <td className="td text-muted">
                      {report.owner_email === user?.email ? "You" : report.owner_email}
                    </td>
                    <td className="td text-muted">{formatDateTime(report.updated_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
}

function CreateReportPanel({ onCreated }: { onCreated: () => void }) {
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [isShared, setIsShared] = useState(false);
  const [selected, setSelected] = useState<number[]>([]);
  const [candidates, setCandidates] = useState<Prediction[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    let cancelled = false;

    // Offer the most consequential assessments first - that is what a report is
    // usually about.
    void (async () => {
      try {
        const data = await api.predictions({ ordering: "-probability", page_size: 25 });
        if (!cancelled) setCandidates(data.results);
      } catch {
        if (!cancelled) setCandidates([]);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  function toggle(id: number) {
    setSelected((current) =>
      current.includes(id) ? current.filter((value) => value !== id) : [...current, id],
    );
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await api.createReport({ title, summary, is_shared: isShared, prediction_ids: selected });
      onCreated();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Could not create the report.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Panel title="New report">
      <form onSubmit={submit} className="space-y-4 px-5 py-4">
        <ErrorNote message={error} />

        <Field label="Title">
          <input
            required
            className="input"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Weekly conjunction summary"
          />
        </Field>

        <Field label="Summary">
          <textarea
            className="input min-h-[80px]"
            value={summary}
            onChange={(event) => setSummary(event.target.value)}
            placeholder="What this report covers and what it concludes."
          />
        </Field>

        <div>
          <span className="label">Include assessments ({selected.length} selected)</span>
          <div className="max-h-64 overflow-y-auto rounded-lg border border-hull">
            {candidates.length === 0 ? (
              <p className="px-4 py-6 text-center text-sm text-muted">
                No assessments available yet.
              </p>
            ) : (
              candidates.map((prediction) => (
                <label
                  key={prediction.id}
                  className="flex cursor-pointer items-center gap-3 border-b border-hull/60 px-4 py-2.5 text-sm last:border-0 hover:bg-hull/30"
                >
                  <input
                    type="checkbox"
                    className="accent-accent"
                    checked={selected.includes(prediction.id)}
                    onChange={() => toggle(prediction.id)}
                  />
                  <RiskBadge level={prediction.risk_level} size="sm" />
                  <span className="truncate">
                    {prediction.primary_name || "Primary"}{" "}
                    <span className="text-muted">vs {prediction.secondary_name || "Secondary"}</span>
                  </span>
                  <span className="mono ml-auto text-xs text-muted">
                    {prediction.probability.toExponential(2)}
                  </span>
                </label>
              ))
            )}
          </div>
        </div>

        <label className="flex cursor-pointer items-center gap-2 text-sm text-muted">
          <input
            type="checkbox"
            className="accent-accent"
            checked={isShared}
            onChange={(event) => setIsShared(event.target.checked)}
          />
          Share with all signed-in users (read-only)
        </label>

        <button type="submit" className="btn-primary" disabled={submitting || !title}>
          {submitting && <Spinner className="border-void/40 border-t-void" />}
          Create report
        </button>
      </form>
    </Panel>
  );
}
