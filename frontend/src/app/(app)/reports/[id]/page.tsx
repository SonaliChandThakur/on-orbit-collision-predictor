"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { RiskDonut } from "@/components/charts";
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
import { useAuth } from "@/lib/auth";
import {
  actionLabel,
  formatDateTime,
  formatDistance,
  formatProbabilityPlain,
} from "@/lib/format";
import type { Report, RiskLevel } from "@/lib/types";

export default function ReportDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const id = Number(params.id);

  const [report, setReport] = useState<Report | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [draft, setDraft] = useState({ title: "", summary: "", notes: "", status: "DRAFT", is_shared: false });

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      if (!Number.isFinite(id)) {
        if (!cancelled) setLoading(false);
        return;
      }
      try {
        const data = await api.report(id);
        if (cancelled) return;
        setReport(data);
        setDraft({
          title: data.title,
          summary: data.summary,
          notes: data.notes,
          status: data.status,
          is_shared: data.is_shared,
        });
        setError(null);
      } catch (caught) {
        if (cancelled) return;
        setError(caught instanceof ApiError ? caught.detail : "Could not load this report.");
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [id]);

  const isOwner = Boolean(report && user && (report.owner_email === user.email || user.is_admin));

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const updated = await api.updateReport(id, {
        title: draft.title,
        summary: draft.summary,
        notes: draft.notes,
        status: draft.status as Report["status"],
        is_shared: draft.is_shared,
      });
      setReport(updated);
      setEditing(false);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Could not save the report.");
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    if (!window.confirm("Delete this report? The underlying assessments are kept.")) return;
    try {
      await api.deleteReport(id);
      router.push("/reports");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Could not delete the report.");
    }
  }

  async function exportJson() {
    try {
      const data = await api.exportReport(id);
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);

      const link = document.createElement("a");
      link.href = url;
      link.download = `report-${id}.json`;
      link.click();

      // Revoking immediately can cancel the download in some browsers, so give
      // the click a moment to be handled first.
      setTimeout(() => URL.revokeObjectURL(url), 1_000);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.detail : "Export failed.");
    }
  }

  if (loading && !report) {
    return (
      <Panel>
        <LoadingBlock label="Loading report" />
      </Panel>
    );
  }

  if (!report) {
    return (
      <>
        <ErrorNote message={error} />
        <Panel>
          <EmptyState
            title="Report not found"
            description="It may have been deleted, or it belongs to another user and is not shared."
            action={
              <Link href="/reports" className="btn-secondary">
                Back to reports
              </Link>
            }
          />
        </Panel>
      </>
    );
  }

  const breakdown = report.predictions.reduce<Partial<Record<RiskLevel, number>>>(
    (accumulator, prediction) => {
      accumulator[prediction.risk_level] = (accumulator[prediction.risk_level] ?? 0) + 1;
      return accumulator;
    },
    {},
  );

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <Link href="/reports" className="text-xs text-muted hover:text-accent">
            ← Reports
          </Link>
          <h1 className="mt-1.5 truncate text-xl font-semibold tracking-tight">{report.title}</h1>
          <p className="mt-1 text-xs text-muted">
            {report.status} · {report.owner_email} · updated {formatDateTime(report.updated_at)}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-secondary" onClick={exportJson}>
            Export JSON
          </button>
          {isOwner && (
            <>
              <button type="button" className="btn-secondary" onClick={() => setEditing((open) => !open)}>
                {editing ? "Cancel" : "Edit"}
              </button>
              <button type="button" className="btn-danger" onClick={remove}>
                Delete
              </button>
            </>
          )}
        </div>
      </header>

      <ErrorNote message={error} />

      {editing ? (
        <Panel title="Edit report">
          <div className="space-y-4 px-5 py-4">
            <Field label="Title">
              <input
                className="input"
                value={draft.title}
                onChange={(event) => setDraft({ ...draft, title: event.target.value })}
              />
            </Field>
            <Field label="Summary">
              <textarea
                className="input min-h-[80px]"
                value={draft.summary}
                onChange={(event) => setDraft({ ...draft, summary: event.target.value })}
              />
            </Field>
            <Field label="Analyst notes">
              <textarea
                className="input min-h-[140px]"
                value={draft.notes}
                onChange={(event) => setDraft({ ...draft, notes: event.target.value })}
              />
            </Field>
            <div className="flex flex-wrap items-end gap-4">
              <Field label="Status">
                <select
                  className="input w-44"
                  value={draft.status}
                  onChange={(event) => setDraft({ ...draft, status: event.target.value })}
                >
                  {["DRAFT", "FINAL", "ARCHIVED"].map((option) => (
                    <option key={option} value={option}>
                      {option}
                    </option>
                  ))}
                </select>
              </Field>
              <label className="flex cursor-pointer items-center gap-2 pb-2 text-sm text-muted">
                <input
                  type="checkbox"
                  className="accent-accent"
                  checked={draft.is_shared}
                  onChange={(event) => setDraft({ ...draft, is_shared: event.target.checked })}
                />
                Shared with all signed-in users
              </label>
              <button type="button" className="btn-primary ml-auto" onClick={save} disabled={saving}>
                {saving && <Spinner className="border-void/40 border-t-void" />}
                Save changes
              </button>
            </div>
          </div>
        </Panel>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <Panel title="Summary" className="lg:col-span-2">
            <div className="space-y-4 px-5 py-4">
              <p className="text-sm leading-relaxed text-ink/90">
                {report.summary || <span className="text-muted">No summary.</span>}
              </p>
              {report.notes && (
                <div className="border-t border-hull pt-4">
                  <p className="text-xs uppercase tracking-wider text-muted">Analyst notes</p>
                  <p className="mt-2 whitespace-pre-line text-sm leading-relaxed text-muted">
                    {report.notes}
                  </p>
                </div>
              )}
            </div>
          </Panel>

          <Panel title="Risk mix">
            <RiskDonut breakdown={breakdown} size={160} />
          </Panel>
        </div>
      )}

      <Panel title={`Assessments (${report.predictions.length})`}>
        {report.predictions.length === 0 ? (
          <EmptyState
            title="No assessments in this report"
            description="Edit the report from the Reports page to attach assessments."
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
                  <th className="th">Action</th>
                </tr>
              </thead>
              <tbody>
                {report.predictions.map((prediction) => (
                  <tr key={prediction.id} className="row">
                    <td className="td">
                      <Link href={`/conjunctions/${prediction.cdm}`} className="hover:text-accent">
                        {prediction.primary_name || "Primary"}
                      </Link>
                    </td>
                    <td className="td text-muted">{prediction.secondary_name || "Secondary"}</td>
                    <td className="td text-muted">{formatDateTime(prediction.tca)}</td>
                    <td className="td mono">{formatDistance(prediction.miss_distance_km)}</td>
                    <td className="td mono">{formatProbabilityPlain(prediction.probability)}</td>
                    <td className="td">
                      <RiskBadge level={prediction.risk_level} size="sm" />
                    </td>
                    <td className="td text-muted">{actionLabel(prediction.recommended_action)}</td>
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
