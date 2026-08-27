"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import {
  EmptyState,
  ErrorNote,
  LoadingBlock,
  Panel,
  RiskBadge,
  Spinner,
} from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import { useCanWrite } from "@/lib/auth";
import {
  formatDateTime,
  formatDistance,
  formatLeadTime,
  formatProbabilityPlain,
  objectTypeLabel,
} from "@/lib/format";
import type { CdmSummary, RiskLevel } from "@/lib/types";

const PAGE_SIZE = 20;

const RISK_FILTERS: { label: string; value: string }[] = [
  { label: "All", value: "" },
  { label: "Actionable", value: "CRITICAL,HIGH" },
  { label: "Critical", value: "CRITICAL" },
  { label: "High", value: "HIGH" },
  { label: "Medium", value: "MEDIUM" },
  { label: "Low", value: "LOW" },
];

const SORTS = [
  { label: "Soonest TCA", value: "tca" },
  { label: "Highest Pc", value: "-latest_pc" },
  { label: "Closest miss", value: "miss_distance" },
  { label: "Newest", value: "-created_at" },
];

export default function ConjunctionsPage() {
  const canWrite = useCanWrite();

  const [rows, setRows] = useState<CdmSummary[]>([]);
  const [count, setCount] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [risk, setRisk] = useState("");
  const [upcomingOnly, setUpcomingOnly] = useState(true);
  const [ordering, setOrdering] = useState("tca");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [showIngest, setShowIngest] = useState(false);

  const [reloadToken, setReloadToken] = useState(0);
  const reload = useCallback(() => setReloadToken((token) => token + 1), []);

  useEffect(() => {
    let cancelled = false;
    // Debounced so typing in the search box does not fire a request per
    // keystroke. `cancelled` matters as much as the debounce: without it, a slow
    // response for an earlier query can land after a newer one and repopulate
    // the table with stale rows.
    const timer = setTimeout(() => {
      void (async () => {
        try {
          const data = await api.cdms({
            page,
            page_size: PAGE_SIZE,
            search: search || undefined,
            risk_level: risk || undefined,
            upcoming: upcomingOnly ? true : undefined,
            ordering,
          });
          if (cancelled) return;
          setRows(data.results);
          setCount(data.count);
          setError(null);
        } catch (caught) {
          if (cancelled) return;
          setError(caught instanceof ApiError ? caught.detail : "Could not load conjunctions.");
        } finally {
          if (!cancelled) setLoading(false);
        }
      })();
    }, 250);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [page, search, risk, upcomingOnly, ordering, reloadToken]);

  // Any filter change invalidates the current page number. Resetting inside the
  // change handlers keeps this out of an effect.
  const resetToFirstPage = useCallback(() => {
    setPage(1);
    setLoading(true);
  }, []);

  const totalPages = Math.max(1, Math.ceil(count / PAGE_SIZE));

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Conjunctions</h1>
          <p className="mt-1 text-sm text-muted">
            {count.toLocaleString()} conjunction data message{count === 1 ? "" : "s"} on file.
          </p>
        </div>
        {canWrite && (
          <button
            type="button"
            className="btn-secondary"
            onClick={() => setShowIngest((open) => !open)}
          >
            {showIngest ? "Close" : "Ingest CDM"}
          </button>
        )}
      </header>

      {showIngest && <IngestPanel onIngested={reload} />}

      <Panel>
        <div className="flex flex-wrap items-center gap-3 border-b border-hull px-4 py-3">
          <input
            className="input max-w-xs"
            placeholder="Search name, designator, message ID…"
            value={search}
            onChange={(event) => {
              setSearch(event.target.value);
              resetToFirstPage();
            }}
          />

          <div className="flex flex-wrap gap-1">
            {RISK_FILTERS.map((filter) => (
              <button
                key={filter.value}
                type="button"
                onClick={() => {
                  setRisk(filter.value);
                  resetToFirstPage();
                }}
                className={`rounded-lg px-2.5 py-1.5 text-xs transition-colors ${
                  risk === filter.value ? "bg-accent/20 text-accent" : "text-muted hover:bg-hull/50"
                }`}
              >
                {filter.label}
              </button>
            ))}
          </div>

          <label className="flex cursor-pointer items-center gap-2 text-xs text-muted">
            <input
              type="checkbox"
              checked={upcomingOnly}
              onChange={(event) => {
                setUpcomingOnly(event.target.checked);
                resetToFirstPage();
              }}
              className="accent-accent"
            />
            Upcoming only
          </label>

          <select
            className="input ml-auto w-auto text-xs"
            value={ordering}
            onChange={(event) => {
              setOrdering(event.target.value);
              resetToFirstPage();
            }}
          >
            {SORTS.map((sort) => (
              <option key={sort.value} value={sort.value}>
                {sort.label}
              </option>
            ))}
          </select>
        </div>

        <ErrorNote message={error} />

        {loading && rows.length === 0 ? (
          <LoadingBlock label="Loading conjunctions" />
        ) : rows.length === 0 ? (
          <EmptyState
            title="No conjunctions match these filters"
            description="Try clearing the risk filter or turning off 'upcoming only'."
          />
        ) : (
          <div className="table-wrap">
            <table className="w-full">
              <thead>
                <tr>
                  <th className="th">Primary</th>
                  <th className="th">Secondary</th>
                  <th className="th">TCA</th>
                  <th className="th">Lead</th>
                  <th className="th">Miss</th>
                  <th className="th">Pc</th>
                  <th className="th">Risk</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((cdm) => (
                  <tr key={cdm.id} className="row">
                    <td className="td">
                      <Link
                        href={`/conjunctions/${cdm.id}`}
                        className="font-medium hover:text-accent"
                      >
                        {cdm.sat1_object_name || cdm.sat1_object_designator || "—"}
                      </Link>
                      <span className="mono ml-2 text-xs text-muted">
                        {cdm.sat1_object_designator}
                      </span>
                    </td>
                    <td className="td">
                      <span className="text-muted">
                        {cdm.sat2_object_name || cdm.sat2_object_designator || "—"}
                      </span>
                      <span className="ml-2 text-xs text-muted/70">
                        {objectTypeLabel(cdm.sat2_object_type)}
                      </span>
                    </td>
                    <td className="td text-muted">{formatDateTime(cdm.tca)}</td>
                    <td className="td">{formatLeadTime(cdm.tca)}</td>
                    <td className="td mono">{formatDistance(cdm.miss_distance_km)}</td>
                    <td className="td mono">{formatProbabilityPlain(cdm.latest_probability)}</td>
                    <td className="td">
                      <RiskBadge level={cdm.latest_risk_level as RiskLevel | null} size="sm" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex items-center justify-between gap-3 border-t border-hull px-4 py-3">
          <span className="text-xs text-muted">
            Page {page} of {totalPages}
            {loading && rows.length > 0 && <Spinner className="ml-3 align-middle" />}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              className="btn-secondary px-3 py-1.5 text-xs"
              disabled={page <= 1}
              onClick={() => {
                setLoading(true);
                setPage((current) => Math.max(1, current - 1));
              }}
            >
              Previous
            </button>
            <button
              type="button"
              className="btn-secondary px-3 py-1.5 text-xs"
              disabled={page >= totalPages}
              onClick={() => {
                setLoading(true);
                setPage((current) => current + 1);
              }}
            >
              Next
            </button>
          </div>
        </div>
      </Panel>
    </div>
  );
}

const SAMPLE_CDM = `{
  "CCSDS_CDM_VERS": "1.0",
  "CREATION_DATE": "2026-01-05T12:00:00Z",
  "ORIGINATOR": "CSSI/18SDS",
  "MESSAGE_ID": "CDM-EXAMPLE-0001",
  "TCA": "2026-01-08T04:31:00Z",
  "MISS_DISTANCE": "412.5",
  "SAT1_OBJECT_NAME": "RADARSAT-2",
  "SAT1_OBJECT_DESIGNATOR": "32382",
  "SAT1_OBJECT_TYPE": "PAYLOAD",
  "SAT1_MANEUVERABLE": "YES",
  "SAT1_X": "7000.0", "SAT1_Y": "0.0", "SAT1_Z": "0.0",
  "SAT1_X_DOT": "0.0", "SAT1_Y_DOT": "7.546", "SAT1_Z_DOT": "0.0",
  "SAT1_CR_R": "2500.0", "SAT1_CT_R": "-1200.0", "SAT1_CT_T": "40000.0",
  "SAT1_CN_R": "0.0", "SAT1_CN_T": "0.0", "SAT1_CN_N": "3600.0",
  "SAT2_OBJECT_NAME": "COSMOS 2251 DEB",
  "SAT2_OBJECT_DESIGNATOR": "34567",
  "SAT2_OBJECT_TYPE": "DEBRIS",
  "SAT2_MANEUVERABLE": "NO",
  "SAT2_X": "7000.0", "SAT2_Y": "0.0", "SAT2_Z": "0.4125",
  "SAT2_X_DOT": "0.0", "SAT2_Y_DOT": "0.0", "SAT2_Z_DOT": "7.546",
  "SAT2_CR_R": "10000.0", "SAT2_CT_R": "-5000.0", "SAT2_CT_T": "250000.0",
  "SAT2_CN_R": "0.0", "SAT2_CN_T": "0.0", "SAT2_CN_N": "14400.0"
}`;

function IngestPanel({ onIngested }: { onIngested: () => void }) {
  const [text, setText] = useState(SAMPLE_CDM);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function submit() {
    setError(null);
    setMessage(null);
    setSubmitting(true);
    try {
      const parsed = JSON.parse(text);
      if (Array.isArray(parsed)) {
        const created = await api.bulkCreateCdms(parsed);
        setMessage(`Ingested ${created.length} CDMs.`);
      } else {
        const created = await api.createCdm(parsed);
        setMessage(`Ingested ${created.message_id}.`);
      }
      onIngested();
    } catch (caught) {
      if (caught instanceof SyntaxError) setError("That is not valid JSON.");
      else if (caught instanceof ApiError) setError(caught.detail);
      else setError("Ingest failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Panel title="Ingest a Conjunction Data Message">
      <div className="space-y-3 px-5 py-4">
        <p className="text-sm text-muted">
          Paste a CCSDS CDM as JSON, or an array of them. Uppercase keys are expected; fields
          the schema does not model are preserved rather than dropped. This is the same
          endpoint providers post to at{" "}
          <code className="mono text-accent">POST /api/cdms/create/</code>.
        </p>

        <textarea
          className="input min-h-[220px] font-mono text-xs"
          value={text}
          spellCheck={false}
          onChange={(event) => setText(event.target.value)}
        />

        <ErrorNote message={error} />
        {message && (
          <div className="rounded-lg border border-accent/40 bg-accent/10 px-4 py-2.5 text-sm text-accent">
            {message}
          </div>
        )}

        <div className="flex gap-2">
          <button type="button" className="btn-primary" disabled={submitting} onClick={submit}>
            {submitting && <Spinner className="border-void/40 border-t-void" />}
            Ingest
          </button>
          <button type="button" className="btn-ghost" onClick={() => setText(SAMPLE_CDM)}>
            Reset to example
          </button>
        </div>
      </div>
    </Panel>
  );
}
